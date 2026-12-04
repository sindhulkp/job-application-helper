"""Resume parser: text -> {"skills", "experience", "education", "summary"}.

Live mode: ask the LLM for JSON, validate it, and fall back to the
rule-based parse if the JSON is invalid or incomplete. Mock mode:
rule-based parse only (section headers + skill keyword scan). Never
crashes on odd input — worst case it returns empty lists and a short
summary made from the first lines of the text.
"""

import json
import re

from .. import llm

# Common skill keywords scanned in mock mode (case-insensitive).
_SKILL_KEYWORDS = [
    # languages / data
    "python", "sql", "java", "javascript", "typescript", "r", "scala",
    "c++", "c#", "go", "ruby", "php", "html", "css",
    # data / BI
    "power bi", "tableau", "excel", "dax", "etl", "spark", "pandas",
    "numpy", "snowflake", "databricks", "airflow", "dbt", "looker",
    "google analytics", "oracle", "salesforce", "power apps",
    "power automate", "ssis", "ssrs", "redshift", "bigquery",
    # ml / ai
    "machine learning", "deep learning", "nlp", "tensorflow", "pytorch",
    "scikit-learn", "llm", "prompt engineering", "langchain",
    # engineering / tools
    "git", "github", "docker", "kubernetes", "aws", "azure", "gcp",
    "linux", "rest api", "graphql", "fastapi", "django", "flask",
    "react", "node.js", "node", "agile", "scrum", "jira",
    "communication", "leadership", "problem solving", "teamwork",
]

_SECTION_HEADERS = {
    "experience": ("experience", "work experience", "employment",
                   "work history", "professional experience"),
    "education": ("education", "academic", "qualifications"),
    "skills": ("skills", "technical skills", "core skills", "competencies"),
    "summary": ("summary", "profile", "objective", "about"),
    "certifications": ("certifications", "certification", "certificates",
                        "licenses", "licences"),
    "projects": ("projects", "personal projects", "key projects",
                 "selected projects"),
}

_DATE_RE = re.compile(
    r"(\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}"
    r"|\b\d{4}\b)\s*(?:[-–—to]+\s*"
    r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}"
    r"|\d{4}|present|current))?",
    re.IGNORECASE,
)


def _clean_lines(text: str) -> list[str]:
    lines = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line:
            lines.append(line)
    return lines


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    """Group lines under the section header they follow."""
    sections: dict[str, list[str]] = {"experience": [], "education": [],
                                       "skills": [], "summary": [],
                                       "certifications": [], "projects": [],
                                       "other": []}
    current = "other"
    for line in lines:
        header = line.strip().rstrip(":").lower()
        matched = None
        for key, names in _SECTION_HEADERS.items():
            if header in names:
                matched = key
                break
        if matched:
            current = matched
            continue
        sections[current].append(line)
    return sections


def _scan_skills(text: str) -> list[str]:
    lowered = (text or "").lower()
    found = []
    for kw in _SKILL_KEYWORDS:
        # Match on non-alphanumeric boundaries so "Python," or "(SQL)"
        # count, but "GitHub" does not match "git".
        if re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", lowered):
            found.append(kw)
    # Keep order of first appearance in the text for readability.
    found.sort(key=lambda kw: lowered.find(kw))
    return found


def _parse_experience(section_lines: list[str]) -> list[dict]:
    """Best-effort job blocks: a line with a date range starts a job;
    following bullet lines attach to it."""
    jobs = []
    current = None
    for line in section_lines:
        bullet = line.lstrip("•-*–— ").strip()
        date_match = _DATE_RE.search(line)
        if date_match and not line.startswith(("•", "-", "*")):
            # Looks like a job header: "Title — Company, Dates"
            title, company = _split_title_company(line, date_match)
            current = {
                "title": title,
                "company": company,
                "dates": date_match.group(0).strip(),
                "bullets": [],
            }
            jobs.append(current)
        elif current is not None:
            current["bullets"].append(bullet)
        elif bullet:
            # Lines before any dated header: keep as a loose job.
            current = {"title": bullet, "company": "", "dates": "", "bullets": []}
            jobs.append(current)
    return jobs


def _split_title_company(line: str, date_match) -> tuple[str, str]:
    head = line[: date_match.start()].strip(" ,–—-|")
    # Common shapes: "Title, Company" / "Title — Company" / "Company — Title"
    for sep in (" — ", " – ", " | ", ", "):
        if sep in head:
            left, right = head.split(sep, 1)
            return left.strip(), right.strip()
    return head, ""


def _rule_based_parse(text: str) -> dict:
    lines = _clean_lines(text)
    sections = _split_sections(lines)
    skills = _scan_skills("\n".join(sections["skills"]) or text)
    if not skills:
        skills = _scan_skills(text)
    experience = _parse_experience(sections["experience"])
    if not experience and sections["other"]:
        # No experience header: try the whole text minus skills/education.
        experience = _parse_experience(sections["other"])
    education = sections["education"]
    summary_lines = sections["summary"] or lines[:2]
    summary = " ".join(summary_lines)[:500]
    return {
        "skills": skills,
        "experience": experience,
        "education": education,
        "certifications": sections["certifications"],
        "projects": sections["projects"],
        "summary": summary,
    }


def _validate_parsed(data) -> dict | None:
    if not isinstance(data, dict):
        return None
    skills = data.get("skills")
    experience = data.get("experience")
    education = data.get("education")
    summary = data.get("summary")
    if not isinstance(skills, list) or not isinstance(experience, list):
        return None
    if not isinstance(education, list):
        education = []
    if not isinstance(summary, str):
        summary = ""
    certifications = data.get("certifications")
    projects = data.get("projects")
    if not isinstance(certifications, list):
        certifications = []
    if not isinstance(projects, list):
        projects = []
    clean_exp = []
    for job in experience:
        if not isinstance(job, dict):
            continue
        bullets = job.get("bullets")
        clean_exp.append({
            "title": str(job.get("title", "")),
            "company": str(job.get("company", "")),
            "dates": str(job.get("dates", "")),
            "bullets": [str(b) for b in bullets] if isinstance(bullets, list) else [],
        })
    return {
        "skills": [str(s) for s in skills],
        "experience": clean_exp,
        "education": [str(e) for e in education],
        "certifications": [str(c) for c in certifications],
        "projects": [str(p) for p in projects],
        "summary": summary,
    }


def parse_resume(text: str) -> dict:
    """Parse resume text. LLM in live mode, rule-based in mock mode.

    Never raises on odd input; returns the empty-shape dict at worst.
    """
    text = text or ""
    if llm.MODE == "live":
        system = (
            "You parse resumes into JSON. Return ONLY a JSON object with "
            "keys: skills (list of strings), experience (list of objects "
            "with title, company, dates, bullets), education (list of "
            "strings), certifications (list of strings), projects (list "
            "of strings), summary (one short string). Do not invent facts "
            "that are not in the resume text."
        )
        try:
            raw = llm.complete(system, text, json_mode=True)
            parsed = _validate_parsed(json.loads(raw))
            if parsed is not None:
                return parsed
        except (llm.LLMError, json.JSONDecodeError, ValueError):
            pass  # fall through to the rule-based parse
    return _rule_based_parse(text)
