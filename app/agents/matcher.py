"""Matcher: score a resume against a job, 0–100, with gaps,
strengths, and evidence.

Evidence is the point of this agent: every resume line it cites must
be a REAL line from the resume text. Lines are never invented. In
live mode the LLM's evidence is checked against the resume text and
any invented line discards the whole LLM answer in favour of the
rule-based score. In mock mode the score is keyword overlap between
each requirement and the resume lines.
"""

import json
import re

from .. import llm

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


def _rule_based_match(resume_text: str, parsed: dict, extracted: dict) -> dict:
    resume_lines = _clean_lines(resume_text)
    resume_lower = (resume_text or "").lower()
    requirements = list(dict.fromkeys(
        [str(r) for r in extracted.get("requirements", [])]
        + [str(m) for m in extracted.get("must_haves", [])]
    ))
    must_haves = {str(m).strip().lower() for m in extracted.get("must_haves", [])}
    keywords = [str(k) for k in extracted.get("keywords", [])]

    evidence: list[dict] = []
    gaps: list[str] = []
    strengths: list[str] = []
    weighted_total = 0.0
    weighted_hit = 0.0
    for req in requirements:
        weight = 2.0 if req.strip().lower() in must_haves else 1.0
        weighted_total += weight
        lines = _lines_for_requirement(req, resume_lines)
        if lines:
            weighted_hit += weight
            evidence.append({"requirement": req, "resume_lines": lines})
            if len(lines) >= 2:
                strengths.append(req)
        else:
            gaps.append(req)

    missing_keywords = [kw for kw in keywords
                        if kw.lower() not in resume_lower]
    for kw in missing_keywords[:5]:
        gaps.append(f"Keyword not shown on resume: {kw}")

    if weighted_total:
        score = round(100 * weighted_hit / weighted_total)
    else:
        score = 0
    # A resume that covers most keywords but lists no formal
    # requirements still deserves a middle score, not zero.
    if not requirements and keywords:
        covered = len(keywords) - len(missing_keywords)
        score = round(100 * covered / max(len(keywords), 1))
    return {
        "score": max(0, min(100, score)),
        "gaps": gaps,
        "strengths": strengths,
        "evidence": evidence,
    }


def _validate_match(data, resume_text: str) -> dict | None:
    """Validate an LLM match; reject it if any cited line is invented."""
    if not isinstance(data, dict):
        return None
    score = data.get("score")
    gaps = data.get("gaps")
    strengths = data.get("strengths")
    evidence = data.get("evidence")
    if not isinstance(score, (int, float)):
        return None
    if not isinstance(gaps, list) or not isinstance(strengths, list):
        return None
    if not isinstance(evidence, list):
        return None
    resume_lower = (resume_text or "").lower()
    clean_evidence = []
    for item in evidence:
        if not isinstance(item, dict):
            return None
        req = item.get("requirement")
        lines = item.get("resume_lines")
        if not isinstance(req, str) or not isinstance(lines, list):
            return None
        # Every cited line must appear verbatim in the resume text.
        real_lines = [str(ln) for ln in lines
                      if str(ln).strip().lower() in resume_lower]
        if len(real_lines) != len(lines):
            return None  # invented line: reject the whole LLM answer
        if real_lines:
            clean_evidence.append({"requirement": req, "resume_lines": real_lines})
    return {
        "score": max(0, min(100, round(score))),
        "gaps": [str(g) for g in gaps],
        "strengths": [str(s) for s in strengths],
        "evidence": clean_evidence,
    }


def match_resume_job(resume_text: str, parsed: dict, extracted: dict) -> dict:
    """Score a resume against a job. LLM in live mode, rule-based in
    mock mode. Never raises; returns the empty-shape dict at worst.
    """
    resume_text = resume_text or ""
    parsed = parsed or {}
    extracted = extracted or {}
    if llm.MODE == "live":
        system = (
            "You score a resume against a job description. Return ONLY "
            "a JSON object with keys: score (integer 0-100), gaps (list "
            "of strings: what the job asks for that the resume does not "
            "show), strengths (list of strings: requirements the resume "
            "clearly meets), evidence (list of objects with requirement "
            "and resume_lines: lines copied VERBATIM from the resume "
            "text that support that requirement). Copy resume lines "
            "exactly — never paraphrase, never invent a line."
        )
        user = (
            "RESUME:\n" + resume_text
            + "\n\nJOB REQUIREMENTS:\n"
            + "\n".join(extracted.get("requirements", []))
            + "\nMUST-HAVES:\n"
            + "\n".join(extracted.get("must_haves", []))
            + "\nKEYWORDS:\n" + ", ".join(extracted.get("keywords", []))
        )
        try:
            raw = llm.complete(system, user, json_mode=True)
            validated = _validate_match(json.loads(raw), resume_text)
            if validated is not None:
                return validated
        except (llm.LLMError, json.JSONDecodeError, ValueError):
            pass  # fall through to the rule-based score
    return _rule_based_match(resume_text, parsed, extracted)
