"""Matcher: score a resume against a job, 0–100, with gaps,
strengths, and evidence.

The score is explainable and rule-based by design, in both mock
and live mode, so it can be audited instead of trusted: it is
computed from the actual resume text and the extracted job
requirements, never from a random number and never from an LLM
guess. Weights (Sprint 5, per the product spec):

    technical / professional skills      40%
    relevant work experience             25%
    job-responsibilities alignment       20%
    education and certifications         10%
    additional preferred qualifications   5%

Each component is a 0–100 coverage figure with its own plain-words
meaning, and the result carries the per-component breakdown plus a
short explanation of how the score was calculated. Scores are
estimated compatibility, not guaranteed ATS scores or hiring
probabilities. Categories: 90–100 Excellent, 80–89 Strong,
70–79 Good, 60–69 Moderate, below 60 Low.

Evidence is the point of this agent: every resume line it cites
must be a REAL line from the resume text. Lines are never invented.
"""

import re

_WEIGHTS = {
    "skills": 0.40,
    "experience": 0.25,
    "responsibilities": 0.20,
    "education": 0.10,
    "preferred": 0.05,
}

_EDUCATION_TERMS = (
    "bachelor", "master", "mba", "phd", "degree", "b.s.", "b.sc",
    "m.s.", "m.sc", "certification", "certified", "diploma",
)

_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "you", "your",
    "will", "are", "have", "has", "our", "their", "they", "them",
    "into", "over", "under", "about", "using", "used", "use", "able",
    "work", "team", "role", "job", "years", "year", "experience",
    "strong", "good", "great", "etc", "per", "via", "plus", "also",
    "more", "than", "such", "other", "both", "each", "every", "any",
}


def _clean_lines(text: str) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9+#.]*", (text or "").lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _word_match(line: str, token: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(token) + r"(?![a-z0-9])",
                     line.lower()) is not None


def _lines_for_requirement(requirement: str, resume_lines: list[str],
                           max_lines: int = 3) -> list[str]:
    """Resume lines that actually mention something in the requirement."""
    tokens = _tokens(requirement)
    if not tokens:
        return []
    hits: list[str] = []
    for line in resume_lines:
        if any(_word_match(line, tok) for tok in tokens):
            hits.append(line)
        if len(hits) >= max_lines:
            break
    return hits


def score_category(score: int) -> str:
    if score >= 90:
        return "Excellent Match"
    if score >= 80:
        return "Strong Match"
    if score >= 70:
        return "Good Match"
    if score >= 60:
        return "Moderate Match"
    return "Low Match"


def _fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return 100.0 * numerator / denominator


def _rule_based_match(resume_text: str, parsed: dict, extracted: dict) -> dict:
    resume_text = resume_text or ""
    parsed = parsed or {}
    extracted = extracted or {}
    resume_lines = _clean_lines(resume_text)
    resume_lower = resume_text.lower()
    requirements = list(dict.fromkeys(
        [str(r) for r in extracted.get("requirements", [])]
        + [str(m) for m in extracted.get("must_haves", [])]
    ))
    must_haves = {str(m).strip().lower() for m in extracted.get("must_haves", [])}
    keywords = [str(k) for k in extracted.get("keywords", [])]

    # No job signal at all: nothing to score against.
    if not requirements and not keywords:
        return {
            "score": 0,
            "category": score_category(0),
            "components": {k: 0.0 for k in _WEIGHTS},
            "matching_skills": [],
            "missing_skills": [],
            "gaps": [],
            "strengths": [],
            "evidence": [],
            "explanation": (
                "No requirements or keywords could be read from this job, "
                "so there is nothing to score the resume against."
            ),
            "score_note": (
                "Estimated compatibility, not a guaranteed ATS score or "
                "hiring probability."
            ),
        }

    # --- evidence, strengths, gaps (unchanged contract) ----------------
    evidence: list[dict] = []
    gaps: list[str] = []
    strengths: list[str] = []
    matched_reqs: set[str] = set()
    for req in requirements:
        lines = _lines_for_requirement(req, resume_lines)
        if lines:
            matched_reqs.add(req)
            evidence.append({"requirement": req, "resume_lines": lines})
            if len(lines) >= 2:
                strengths.append(req)
        else:
            gaps.append(req)

    # --- skills (40%): job keywords actually shown on the resume ------
    matching_skills = []
    missing_skills = []
    for kw in keywords:
        if kw.lower() in resume_lower:
            matching_skills.append(kw)
        else:
            missing_skills.append(kw)
    for kw in missing_skills[:5]:
        gaps.append(f"Keyword not shown on resume: {kw}")
    if keywords:
        skills_component = _fraction(len(matching_skills), len(keywords))
    else:
        # No keywords: fall back to requirement coverage.
        skills_component = _fraction(len(matched_reqs), len(requirements))

    # --- experience (25%): requirements about experience / years ------
    exp_reqs = [r for r in requirements
                if "experience" in r.lower() or "year" in r.lower()]
    if exp_reqs:
        exp_matched = sum(1 for r in exp_reqs if r in matched_reqs)
        experience_component = _fraction(exp_matched, len(exp_reqs))
    elif requirements:
        experience_component = _fraction(len(matched_reqs), len(requirements))
    else:
        experience_component = skills_component

    # --- responsibilities (20%): all requirements covered --------------
    if requirements:
        resp_component = _fraction(len(matched_reqs), len(requirements))
    else:
        resp_component = skills_component

    # --- education + certifications (10%) -------------------------------
    edu_terms_found = [
        t for t in _EDUCATION_TERMS
        if any(t in r.lower() for r in requirements)
        or any(t in k.lower() for k in keywords)
    ]
    edu_text = " ".join(
        [str(e) for e in parsed.get("education", [])]
        + [str(c) for c in parsed.get("certifications", [])]
    ).lower()
    if edu_terms_found:
        edu_matched = sum(1 for t in edu_terms_found
                          if t in edu_text or t in resume_lower)
        education_component = _fraction(edu_matched, len(edu_terms_found))
    else:
        # The job states no education requirement: a resume that lists
        # any education scores full here; one with none scores half.
        education_component = 100.0 if parsed.get("education") else 50.0

    # --- preferred qualifications (5%): nice-to-haves -------------------
    preferred_reqs = [r for r in requirements
                      if r.strip().lower() not in must_haves]
    if preferred_reqs:
        pref_matched = sum(1 for r in preferred_reqs if r in matched_reqs)
        preferred_component = _fraction(pref_matched, len(preferred_reqs))
    elif keywords:
        preferred_component = skills_component
    else:
        preferred_component = 100.0

    components = {
        "skills": round(skills_component, 1),
        "experience": round(experience_component, 1),
        "responsibilities": round(resp_component, 1),
        "education": round(education_component, 1),
        "preferred": round(preferred_component, 1),
    }
    total = sum(components[k] * _WEIGHTS[k] for k in _WEIGHTS)
    score = max(0, min(100, round(total)))
    explanation = (
        f"Score {score}/100 = 40% skills ({components['skills']}%) + "
        f"25% experience ({components['experience']}%) + 20% "
        f"responsibilities ({components['responsibilities']}%) + 10% "
        f"education and certifications ({components['education']}%) + "
        f"5% preferred qualifications ({components['preferred']}%). "
        f"{len(matching_skills)} of {len(keywords)} job keywords appear "
        f"on the resume; {len(matched_reqs)} of {len(requirements)} "
        f"requirements are backed by a resume line."
    )
    return {
        "score": score,
        "category": score_category(score),
        "components": components,
        "matching_skills": matching_skills,
        "missing_skills": missing_skills,
        "gaps": gaps,
        "strengths": strengths,
        "evidence": evidence,
        "explanation": explanation,
        "score_note": (
            "Estimated compatibility, not a guaranteed ATS score or "
            "hiring probability."
        ),
    }


def match_resume_job(resume_text: str, parsed: dict, extracted: dict) -> dict:
    """Score a resume against a job with the explainable weighted
    rule-based score. The score is deterministic and auditable in
    both modes, so it is not delegated to the LLM: the LLM is used
    for prose (CV, cover letter) where its output is validated, not
    for a number the user cannot check. Never raises; returns the
    empty-shape dict at worst.
    """
    return _rule_based_match(resume_text or "", parsed or {}, extracted or {})
