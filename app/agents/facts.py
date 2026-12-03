"""Shared fact checks for the document agents (CV Tailor, Cover Letter).

The no-invention rule is the core of Sprint 3: a tailored document may
only use facts from the original resume. These helpers collect the
resume's facts once, then check a piece of generated text against them:

- invented items: a year, a skill, or a dated job header naming an
  employer that does not appear in the resume (the job's own company
  is allowed — a cover letter is addressed to it, and a tailored CV
  may name the role it targets).
- missing facts: an employer, date, or skill from the resume that a
  tailored CV should still contain.

Both agents fall back to their rule-based version when a check fails,
so an invented fact can never reach the user.
"""

import re

from .resume import _SKILL_KEYWORDS

_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")


def collect_facts(parsed: dict, resume_text: str) -> dict:
    """Pull the checkable facts out of a parsed resume."""
    parsed = parsed or {}
    experience = parsed.get("experience") or []
    employers = []
    dates = []
    for job in experience:
        company = str(job.get("company", "")).strip()
        if company:
            employers.append(company)
        dates_str = str(job.get("dates", "")).strip()
        if dates_str:
            dates.append(dates_str)
    skills = [str(s) for s in (parsed.get("skills") or [])]
    years = set(_YEAR_RE.findall(resume_text or ""))
    for date_str in dates:
        years.update(_YEAR_RE.findall(date_str))
    return {
        "employers": employers,
        "dates": dates,
        "years": years,
        "skills": skills,
    }


def _word_present(text: str, phrase: str) -> bool:
    """True if phrase appears in text on word boundaries (case-insensitive)."""
    if not phrase:
        return False
    return re.search(
        r"(?<![a-z0-9])" + re.escape(phrase.lower()) + r"(?![a-z0-9])",
        text.lower(),
    ) is not None


def invented_items(text: str, facts: dict, resume_text: str,
                   allowed_companies: tuple = ()) -> list[str]:
    """List facts in ``text`` that are not in the resume.

    Checks years, skill keywords, and dated job-header lines that name
    an employer the resume never mentions. Returns short descriptions
    of each invented item found (empty list = clean).
    """
    found: list[str] = []
    text = text or ""

    # Years: any 19xx/20xx year in the output must appear in the resume.
    for year in sorted(set(_YEAR_RE.findall(text))):
        if year not in facts["years"]:
            found.append(f"year {year} is not in the original resume")

    # Skills: any known skill keyword in the output must be in the resume.
    for kw in _SKILL_KEYWORDS:
        if _word_present(text, kw) and not _word_present(resume_text, kw):
            found.append(f"skill '{kw}' is not in the original resume")

    # Employers: a line that carries a date RANGE and reads like a job
    # header ("Title — Company, Jan 2021 – Feb 2023") must name an
    # employer from the resume, or the company the application targets.
    # A single year in a bullet ("Automated reporting in 2023") is not
    # a header, so only date ranges are checked here. A dated line is
    # fine if its words are the resume's own words — that covers
    # education lines ("M.S. Computer Science, Florida Atlantic
    # University, 2024 – 2026"), which also carry date ranges but name
    # a school, not an employer.
    _range_re = re.compile(
        r"\b(?:19|20)\d{2}\b.{0,12}?(?:\b(?:19|20)\d{2}\b|present|current)",
        re.IGNORECASE,
    )
    _filler = {"master", "bachelor", "science", "arts", "degree"}
    allowed = [c.lower() for c in facts["employers"]]
    allowed += [str(c).lower() for c in allowed_companies if c]
    for line in text.splitlines():
        line = line.strip()
        if not line or not _range_re.search(line):
            continue
        if "—" not in line and "|" not in line and "," not in line:
            continue
        lowered = line.lower()
        if any(company and company in lowered for company in allowed):
            continue
        # Strip the date range; if the words that remain are the
        # resume's own words, the line is real (e.g. education).
        remainder = _range_re.sub(" ", line)
        remainder = re.sub(r"[^A-Za-z ]", " ", remainder)
        words = [w for w in remainder.lower().split()
                 if len(w) > 3 and w not in _filler]
        if words and sum(1 for w in words if w in resume_text.lower()) >= 0.8 * len(words):
            continue
        # A dated line naming nobody known: treat it as a possible
        # invented employer, but only if it looks like a header
        # (short, and not a plain sentence about a date).
        if len(line) < 120 and not line.endswith("."):
            found.append(
                f"dated line names an employer not in the resume: '{line[:80]}'"
            )
    return found


def missing_facts(text: str, facts: dict) -> list[str]:
    """List resume facts a tailored CV should contain but doesn't."""
    missing: list[str] = []
    for company in facts["employers"]:
        if company.lower() not in text.lower():
            missing.append(f"employer '{company}' is missing")
    for date_str in facts["dates"]:
        years = _YEAR_RE.findall(date_str)
        if years and not any(y in text for y in years):
            missing.append(f"dates '{date_str}' are missing")
    for skill in facts["skills"]:
        if len(skill) > 1 and not _word_present(text, skill):
            missing.append(f"skill '{skill}' is missing")
    return missing
