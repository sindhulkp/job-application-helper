"""CV Tailor: rewrite a resume for one specific job, using ONLY the
facts in the original resume.

Same employers, dates, titles, skills, and education — reworded and
reordered so the parts that match the job come first, and the job's
must-have keywords are mirrored where the resume genuinely has them.
Nothing is ever invented: no new employer, no new date, no skill the
resume does not show.

Live mode: ask the LLM for the tailored CV, then check the answer
against the resume facts (app/agents/facts.py). Any invented employer,
date, or skill — or any missing employer, date, or skill — discards
the LLM answer and falls back to the rule-based version. Mock mode:
rule-based only.
"""

import json
import re

from .. import llm
from .facts import collect_facts, invented_items, missing_facts

_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "you", "your",
    "will", "are", "have", "has", "our", "their", "they", "them",
    "into", "over", "under", "about", "using", "used", "use", "able",
    "work", "team", "role", "job", "years", "year", "experience",
    "strong", "good", "great", "etc", "per", "via", "plus", "also",
    "more", "than", "such", "other", "both", "each", "every", "any",
}


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9+#.]*", (text or "").lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _match_count(text: str, keywords: list[str]) -> int:
    """How many of the job's keywords appear in this text."""
    lowered = (text or "").lower()
    count = 0
    for kw in keywords:
        if kw.lower() in lowered:
            count += 1
    return count


def _display_skill(skill: str) -> str:
    """How a skill reads on the CV. The parser stores skills
    lower-case; a CV should show them the way people write them
    (SQL, Power BI, DAX), not as the parser found them."""
    known = {
        "sql": "SQL", "dax": "DAX", "etl": "ETL", "aws": "AWS",
        "gcp": "GCP", "nlp": "NLP", "llm": "LLM", "css": "CSS",
        "html": "HTML", "c++": "C++", "c#": "C#", "r": "R",
        "power bi": "Power BI", "power apps": "Power Apps",
        "power automate": "Power Automate",
        "google analytics": "Google Analytics",
        "machine learning": "Machine Learning",
        "deep learning": "Deep Learning",
        "prompt engineering": "Prompt Engineering",
        "problem solving": "Problem Solving",
        "rest api": "REST API", "node.js": "Node.js",
        "scikit-learn": "scikit-learn",
    }
    lowered = skill.strip().lower()
    if lowered in known:
        return known[lowered]
    return " ".join(word.capitalize() for word in lowered.split())


def _rule_based_tailor(parsed: dict, extracted: dict) -> dict:
    parsed = parsed or {}
    extracted = extracted or {}
    keywords = [str(k) for k in extracted.get("keywords", [])]
    must_haves = [str(m) for m in extracted.get("must_haves", [])]
    job_words = set()
    for text in extracted.get("requirements", []) + must_haves:
        job_words |= _tokens(str(text))

    skills = [str(s) for s in (parsed.get("skills") or [])]
    # Skills the job asks for come first; the rest keep their order.
    matching_skills = [s for s in skills if s.lower() in
                       {k.lower() for k in keywords}]
    other_skills = [s for s in skills if s not in matching_skills]
    ordered_skills = matching_skills + other_skills

    experience = [dict(job) for job in (parsed.get("experience") or [])]
    # Roles that match the job most come first; bullets inside each role
    # are ordered the same way (matching bullets first).
    for job in experience:
        job["_score"] = _match_count(
            " ".join([job.get("title", ""), job.get("company", "")]
                     + list(job.get("bullets") or [])),
            keywords,
        )
        bullets = list(job.get("bullets") or [])
        matching = [b for b in bullets
                    if _tokens(b) & job_words]
        rest = [b for b in bullets if b not in matching]
        job["_bullets"] = matching + rest
    experience.sort(key=lambda job: -job["_score"])

    education = [str(e) for e in (parsed.get("education") or [])]
    summary = str(parsed.get("summary", "")).strip()

    lines: list[str] = []
    if summary:
        lines.append("Summary")
        lines.append(summary)
        lines.append("")
    if ordered_skills:
        lines.append("Key Skills")
        lines.append(", ".join(_display_skill(s) for s in ordered_skills))
        lines.append("")
    if experience:
        lines.append("Experience")
        for job in experience:
            head = " — ".join(
                part for part in
                [job.get("title", ""), job.get("company", ""),
                 job.get("dates", "")] if part
            )
            lines.append(head)
            for bullet in job["_bullets"]:
                lines.append(f"• {bullet}")
            lines.append("")
    if education:
        lines.append("Education")
        for entry in education:
            lines.append(f"• {entry}")
        lines.append("")

    changes: list[dict] = []
    if matching_skills:
        changes.append({
            "what": "Moved " + ", ".join(_display_skill(s) for s in matching_skills)
                    + " to the top of the skills list",
            "why": "The job posting lists these as requirements or "
                   "must-haves, and your resume already shows them.",
        })
    if len(experience) > 1 and experience[0].get("_score", 0) > 0:
        top = experience[0]
        changes.append({
            "what": "Led the experience section with your "
                    + (top.get("title") or "most recent")
                    + " role at " + (top.get("company") or "your employer"),
            "why": "That role matches the most of what this job asks for, "
                   "so a hiring manager sees the closest fit first.",
        })
    if any(job.get("_bullets") != list(job.get("bullets") or [])
           for job in experience):
        changes.append({
            "what": "Reordered bullets inside each role so the ones "
                    "matching the job come first",
            "why": "The strongest evidence for this job is now at the top "
                   "of each role instead of buried at the bottom.",
        })
    if not changes:
        changes.append({
            "what": "Kept your resume's order and wording",
            "why": "Nothing in this posting singled out one part of your "
                   "resume over another, so there was nothing honest to "
                   "reorder.",
        })
    return {
        "tailored_cv": "\n".join(lines).strip(),
        "changes": changes,
    }


def _validate_tailored(data, resume_text: str, parsed: dict,
                       job_company: str | None) -> dict | None:
    """Validate an LLM tailored CV: shape, no invented facts, and no
    missing employers/dates/skills. Returns None on any failure."""
    if not isinstance(data, dict):
        return None
    cv = data.get("tailored_cv")
    changes = data.get("changes")
    if not isinstance(cv, str) or not cv.strip():
        return None
    if not isinstance(changes, list):
        return None
    clean_changes = []
    for change in changes:
        if not isinstance(change, dict):
            return None
        what = change.get("what")
        why = change.get("why")
        if not isinstance(what, str) or not what.strip():
            return None
        if not isinstance(why, str):
            why = ""
        clean_changes.append({"what": what.strip(), "why": why.strip()})
    facts = collect_facts(parsed, resume_text)
    allowed = (job_company,) if job_company else ()
    if invented_items(cv, facts, resume_text, allowed):
        return None  # invented employer, date, or skill
    if missing_facts(cv, facts):
        return None  # dropped a real employer, date, or skill
    return {"tailored_cv": cv.strip(), "changes": clean_changes}


def tailor_cv(resume_text: str, parsed: dict, extracted: dict,
              job_company: str | None = None) -> dict:
    """Tailor a resume for one job. LLM in live mode, rule-based in
    mock mode. Never raises; returns at least the rule-based version.
    """
    resume_text = resume_text or ""
    parsed = parsed or {}
    extracted = extracted or {}
    if llm.MODE == "live":
        system = (
            "You rewrite a resume to target one specific job. Return "
            "ONLY a JSON object with keys: tailored_cv (a string, the "
            "full rewritten CV in plain text with sections Summary, "
            "Key Skills, Experience, Education) and changes (a list of "
            "objects with what and why, describing each reorder or "
            "rewording you made). Rules, no exceptions: use ONLY facts "
            "from the original resume — the same employers, dates, "
            "titles, skills, and education. Reword and reorder to fit "
            "the job, lead with the experience and skills that match "
            "it, and mirror the posting's must-have keywords where the "
            "resume genuinely has them. NEVER invent an employer, a "
            "date, a title, or a skill. Keep every employer, date, and "
            "skill from the original resume in the tailored CV."
        )
        user = (
            "ORIGINAL RESUME:\n" + resume_text
            + "\n\nJOB REQUIREMENTS:\n"
            + "\n".join(extracted.get("requirements", []))
            + "\nMUST-HAVES:\n"
            + "\n".join(extracted.get("must_haves", []))
            + "\nKEYWORDS:\n" + ", ".join(extracted.get("keywords", []))
        )
        try:
            raw = llm.complete(system, user, json_mode=True)
            validated = _validate_tailored(
                json.loads(raw), resume_text, parsed, job_company
            )
            if validated is not None:
                return validated
        except (llm.LLMError, json.JSONDecodeError, ValueError):
            pass  # fall through to the rule-based version
    return _rule_based_tailor(parsed, extracted)
