"""ATS Advisor: concrete tips for getting this resume past applicant
tracking software for this exact job.

Live mode: ask the LLM for JSON, validate the shape, fall back to the
rule-based tips if the JSON is invalid. Mock mode: rule-based tips
only — missing keywords, format, length, and action verbs, all
computed from the actual resume text and job, never generic filler.
"""

import json
import re

from .. import llm

_ACTION_VERBS = (
    "built", "led", "delivered", "improved", "automated", "designed",
    "developed", "launched", "reduced", "increased", "created",
    "managed", "analyzed", "analysed", "presented", "owned",
    "implemented", "streamlined", "drove", "partnered", "defined",
    "shipped", "optimised", "optimized", "mentored", "coached",
)

_WEAK_OPENINGS = (
    "responsible for", "worked on", "helped with", "involved in",
    "assisted with", "duties included",
)


def _rule_based_tips(resume_text: str, parsed: dict, extracted: dict) -> dict:
    tips: list[dict] = []
    text = resume_text or ""
    lowered = text.lower()
    words = re.findall(r"[a-z0-9]+", lowered)
    word_count = len(words)

    # 1. Missing keywords — the highest-value ATS fix.
    keywords = [str(k) for k in (extracted or {}).get("keywords", [])]
    missing = [kw for kw in keywords if kw.lower() not in lowered]
    if missing:
        shown = ", ".join(missing[:8])
        tips.append({
            "title": f"Add {len(missing)} missing keyword{'s' if len(missing) != 1 else ''}: {shown}",
            "detail": (
                "Applicant tracking software ranks resumes by the exact "
                "words in the job posting. These words appear in the "
                "posting but not in your resume — add the ones you can "
                "honestly claim, in a skills line or inside a bullet "
                "that shows where you used them."
            ),
        })
    else:
        tips.append({
            "title": "Keywords look covered",
            "detail": (
                "Every keyword from this job posting already appears in "
                "your resume, so the ATS keyword screen should pass. "
                "Keep the wording exact — for example, write \"Power BI\" "
                "rather than only \"BI tools\" if the posting says so."
            ),
        })

    # 2. Length.
    if word_count > 900:
        tips.append({
            "title": "Shorten your resume — it is long for an ATS read",
            "detail": (
                f"Your resume is about {word_count} words. Recruiters and "
                "ATS parsers favour one to two pages (roughly 400–700 "
                "words). Cut older or less relevant bullets first, and "
                "keep the bullets that match this job."
            ),
        })
    elif word_count < 200:
        tips.append({
            "title": "Add more detail — your resume is very short",
            "detail": (
                f"Your resume is about {word_count} words. An ATS has "
                "little to match against, and a hiring manager has "
                "little to judge. Add two or three bullets per role "
                "showing what you built and what changed because of it."
            ),
        })

    # 3. Section headings — ATS parsers rely on them.
    sections = (parsed or {}).get("experience") or []
    skills = (parsed or {}).get("skills") or []
    education = (parsed or {}).get("education") or []
    missing_sections = []
    if not sections:
        missing_sections.append("Experience")
    if not skills:
        missing_sections.append("Skills")
    if not education:
        missing_sections.append("Education")
    if missing_sections:
        tips.append({
            "title": "Use clear section headings: " + ", ".join(missing_sections),
            "detail": (
                "ATS software looks for standard headings to sort your "
                "resume into sections. Add a plain heading for each "
                "missing section (for example \"Experience\", \"Skills\", "
                "\"Education\") instead of a creative one."
            ),
        })

    # 4. Action verbs.
    bullets = []
    for job in sections:
        bullets.extend(job.get("bullets") or [])
    if bullets:
        strong = sum(1 for b in bullets
                     if b.strip().lower().split(" ", 1)[0].rstrip(",") in _ACTION_VERBS)
        weak = [b for b in bullets
                if any(b.strip().lower().startswith(w) for w in _WEAK_OPENINGS)]
        if weak:
            tips.append({
                "title": "Replace passive bullet openings with action verbs",
                "detail": (
                    "Some bullets start with phrases like "
                    f"\"{weak[0].strip()[:60]}\". Start each bullet with a "
                    "strong verb instead — built, led, delivered, "
                    "improved, automated — so both the ATS and the hiring "
                    "manager see impact first."
                ),
            })
        elif strong < len(bullets) / 2:
            tips.append({
                "title": "Start more bullets with action verbs",
                "detail": (
                    "Fewer than half of your bullets start with a strong "
                    "action verb. Lead each bullet with what you did — "
                    "built, delivered, automated, improved — followed by "
                    "the result, so the ATS picks up both the verb and "
                    "the skill."
                ),
            })

    # 5. Mirror the job's language.
    must_haves = [str(m) for m in (extracted or {}).get("must_haves", [])]
    uncovered = [m for m in must_haves
                 if not any(w.lower() in lowered for w in m.split() if len(w) > 3)]
    if uncovered:
        tips.append({
            "title": "Mirror the posting's must-have language",
            "detail": (
                "This posting stresses: " + "; ".join(uncovered[:3]) + ". "
                "If you have that experience, say it in the posting's own "
                "words somewhere on your resume — the ATS matches exact "
                "phrases, not synonyms."
            ),
        })

    if not tips:
        tips.append({
            "title": "No major ATS issues for this pair",
            "detail": (
                "Keywords, length, headings, and action verbs all look "
                "fine for this job. The next step is tailoring the CV "
                "wording to this specific posting."
            ),
        })
    return {"tips": tips}


def _validate_tips(data) -> dict | None:
    if not isinstance(data, dict):
        return None
    tips = data.get("tips")
    if not isinstance(tips, list) or not tips:
        return None
    clean = []
    for tip in tips:
        if not isinstance(tip, dict):
            return None
        title = tip.get("title")
        detail = tip.get("detail")
        if not isinstance(title, str) or not title.strip():
            return None
        if not isinstance(detail, str):
            detail = ""
        clean.append({"title": title.strip(), "detail": detail.strip()})
    return {"tips": clean}


def ats_tips(resume_text: str, parsed: dict, extracted: dict) -> dict:
    """ATS tips for this resume vs this job. LLM in live mode,
    rule-based in mock mode. Never raises; returns at least one tip.
    """
    resume_text = resume_text or ""
    parsed = parsed or {}
    extracted = extracted or {}
    if llm.MODE == "live":
        system = (
            "You are an ATS (applicant tracking system) advisor. Return "
            "ONLY a JSON object with key tips: a list of objects with "
            "title and detail. Each tip must be concrete and specific "
            "to THIS resume versus THIS job: missing keywords, format, "
            "length, and action verbs. Do not give generic advice that "
            "would apply to any resume."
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
            validated = _validate_tips(json.loads(raw))
            if validated is not None:
                return validated
        except (llm.LLMError, json.JSONDecodeError, ValueError):
            pass  # fall through to the rule-based tips
    return _rule_based_tips(resume_text, parsed, extracted)
