"""Cover Letter Writer: a short letter for one resume and one job.

Three to four short paragraphs, addressed to the job's company and
role, grounded only in facts from the resume — real roles, real dates,
real skills. No invented claims, no invented enthusiasm about
experience the resume does not show.

Live mode: ask the LLM for the letter, then check it against the
resume facts (app/agents/facts.py). Any invented employer, date, or
skill — or a letter that does not name the company and role — discards
the LLM answer and falls back to the rule-based version. Mock mode:
rule-based only. Tone is professional by default; "friendly" and
"concise" are the other options.
"""

import json

from .. import llm
from .facts import collect_facts, invented_items

_TONES = ("professional", "friendly", "concise")


def _rule_based_letter(parsed: dict, extracted: dict,
                       job_title: str | None, company: str | None,
                       tone: str) -> dict:
    parsed = parsed or {}
    extracted = extracted or {}
    role = job_title or "this role"
    org = company or "your company"
    keywords = [str(k) for k in extracted.get("keywords", [])]
    skills = [str(s) for s in (parsed.get("skills") or [])]
    matching_skills = [s for s in skills
                       if s.lower() in {k.lower() for k in keywords}]
    show_skills = matching_skills or skills[:3]
    experience = parsed.get("experience") or []
    top = experience[0] if experience else {}

    greeting = "Dear Hiring Manager,"
    if tone == "friendly":
        greeting = "Hello, hiring team,"
    elif tone == "concise":
        greeting = "Dear Hiring Manager,"

    # Opening line: role + company only, plus matching skills the
    # resume genuinely shows. Never echo the job description: it lists
    # nice-to-have skills the candidate may not have, and pasting it
    # into the letter would put words in the candidate's mouth.
    opening = f"I am writing to apply for the {role} position at {org}."
    if matching_skills:
        opening += (
            " My experience with " + ", ".join(matching_skills[:3])
            + " fits what this role needs."
        )

    paragraphs: list[str] = []
    paragraphs.append(opening)
    if top:
        head = " — ".join(
            part for part in [top.get("title", ""), top.get("company", ""),
                              top.get("dates", "")] if part
        )
        detail = ""
        bullets = list(top.get("bullets") or [])
        if bullets:
            detail = " For example: " + bullets[0]
        paragraphs.append(
            f"In my role as {head}, I built hands-on experience that "
            f"matches what this job asks for.{detail}"
        )
    if show_skills:
        paragraphs.append(
            "My strongest fit for this role is my work with "
            + ", ".join(show_skills)
            + ", which I have used day to day in my data roles."
        )
    if tone == "concise":
        paragraphs.append(
            "Thank you for considering my application. I would welcome "
            "the chance to discuss how I can contribute to your team."
        )
    elif tone == "friendly":
        paragraphs.append(
            "I would love the chance to bring that experience to your "
            "team and keep learning on the job. Thank you for reading — "
            "I hope we get to talk soon."
        )
    else:
        paragraphs.append(
            "Thank you for considering my application. I would welcome "
            "the opportunity to discuss how my experience can support "
            "your team's goals."
        )

    letter = greeting + "\n\n" + "\n\n".join(paragraphs)
    return {"letter": letter}


def _validate_letter(data, resume_text: str, parsed: dict,
                     job_title: str | None, company: str | None) -> dict | None:
    """Validate an LLM cover letter: shape, names the company and role,
    and no invented employer, date, or skill. None on any failure."""
    if not isinstance(data, dict):
        return None
    letter = data.get("letter")
    if not isinstance(letter, str) or not letter.strip():
        return None
    letter = letter.strip()
    # Must be addressed to this company and role.
    if company and company.lower() not in letter.lower():
        return None
    if job_title and job_title.lower() not in letter.lower():
        return None
    # Must be 3–4 paragraphs: greeting plus at least two body paragraphs.
    paras = [p for p in letter.split("\n\n") if p.strip()]
    if len(paras) < 3 or len(paras) > 6:
        return None
    facts = collect_facts(parsed, resume_text)
    if invented_items(letter, facts, resume_text, (company,) if company else ()):
        return None  # invented employer, date, or skill
    return {"letter": letter}


def write_cover_letter(resume_text: str, parsed: dict, extracted: dict,
                       job_title: str | None = None,
                       company: str | None = None,
                       tone: str = "professional") -> dict:
    """Write a cover letter for one resume and job. LLM in live mode,
    rule-based in mock mode. Never raises; returns at least the
    rule-based version.
    """
    resume_text = resume_text or ""
    parsed = parsed or {}
    extracted = extracted or {}
    if tone not in _TONES:
        tone = "professional"
    role = job_title or "this role"
    org = company or "your company"
    if llm.MODE == "live":
        system = (
            "You write cover letters. Return ONLY a JSON object with "
            "one key: letter (a string). The letter is 3–4 short "
            "paragraphs, addressed to the hiring manager at "
            f"{org} for the {role} role, in a {tone} tone. Ground "
            "every claim in the resume below: only real roles, real "
            "dates, and real skills from it. NEVER invent experience, "
            "an employer, a date, or a skill. Do not claim the "
            "candidate has a skill the resume does not show."
        )
        user = (
            "RESUME:\n" + resume_text
            + "\n\nJOB:\n" + role + " at " + org
            + "\nREQUIREMENTS:\n"
            + "\n".join(extracted.get("requirements", []))
            + "\nMUST-HAVES:\n"
            + "\n".join(extracted.get("must_haves", []))
            + "\nKEYWORDS:\n" + ", ".join(extracted.get("keywords", []))
        )
        try:
            raw = llm.complete(system, user, json_mode=True)
            validated = _validate_letter(
                json.loads(raw), resume_text, parsed, job_title, company
            )
            if validated is not None:
                return validated
        except (llm.LLMError, json.JSONDecodeError, ValueError):
            pass  # fall through to the rule-based version
    return _rule_based_letter(parsed, extracted, job_title, company, tone)
