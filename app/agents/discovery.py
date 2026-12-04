"""Multi-agent job discovery (Sprint 5): the Orchestrator fans a job
search out to specialised worker agents, then scores and verifies
what comes back.

Agents:
  Orchestrator — loads the user's resume + onboarding preferences,
    divides the search by role, delegates to the search agents in
    parallel, then runs matching and verification and consolidates.
  LinkedIn / Indeed / Glassdoor / ZipRecruiter agents — search their
    board through the JSearch aggregator (the only legitimate access:
    those boards have no direct public API and block scraping).
  Dice agent — always reports "unavailable": Dice has no public
    official API, and this app does not scrape it.
  Company Career Portal agent — Adzuna results plus any result whose
    application link is a known applicant-tracking host (Greenhouse,
    Lever, Ashby, Workday, SmartRecruiters, iCIMS, Taleo). It never
    guesses a board identifier and never fabricates a portal listing;
    a configured board list (PORTAL_BOARDS_JSON env var, e.g.
    ["greenhouse:acme"]) is honoured if present, but nothing is
    invented from it.
  Resume Matching agent — the weighted matcher (skills 40, experience
    25, responsibilities 20, education 10, preferred 5) on each job.
  Verification / QC agent — dedupes by title+company+link, drops
    listings with a missing or malformed application link, and drops
    listings whose title shares no word with any preferred role.

If a source is unavailable (no key, API error), that agent reports
its status with a reason and contributes no results — search NEVER
generates fake listings. Demo seed data is never mixed into these
results.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse

from . import jobsearch as jobsearch_agent
from . import jobs as jobs_agent
from . import matcher as matcher_agent

ROLE_SUGGESTIONS = {
    "Full-time": ["Agentic AI Engineer", "Prompt Engineer", "AI Engineer",
                  "Machine Learning Engineer", "Data Analyst",
                  "Business Intelligence Developer"],
    "Internship": ["AI Intern", "Machine Learning Intern",
                   "Data Analyst Intern", "Prompt Engineering Intern"],
    "Contract": ["AI Developer", "Python Developer",
                 "Machine Learning Engineer", "Data Analyst"],
}

ATS_HOSTS = (
    "greenhouse.io", "boards.greenhouse.io", "lever.co", "jobs.lever.co",
    "ashbyhq.com", "myworkdayjobs.com", "workday.com",
    "smartrecruiters.com", "icims.com", "taleo.net",
)

EMPLOYMENT_TYPES = ("Full-time", "Internship", "Contract")
WORK_ARRANGEMENTS = ("Remote", "Hybrid", "On-site")


def role_suggestions(employment_types: list) -> list:
    """Suggested roles for the chosen employment types, deduped, in order."""
    out: list[str] = []
    for emp_type in employment_types or []:
        for role in ROLE_SUGGESTIONS.get(emp_type, []):
            if role not in out:
                out.append(role)
    return out


def _is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse((url or "").strip())
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _is_portal_url(url: str) -> bool:
    host = (urlparse(url or "").netloc or "").lower()
    return any(host == h or host.endswith("." + h) for h in ATS_HOSTS)


def _search_board(board: str, query: str, location: str) -> list:
    """One board's results via JSearch (aggregator), or [] if unavailable."""
    results = jobsearch_agent._jsearch_search(query, location, 10)
    return [r for r in results if r["source"] == board]


def _linkedin_agent(query: str, location: str) -> dict:
    return _board_agent("LinkedIn", query, location)


def _indeed_agent(query: str, location: str) -> dict:
    return _board_agent("Indeed", query, location)


def _glassdoor_agent(query: str, location: str) -> dict:
    return _board_agent("Glassdoor", query, location)


def _ziprecruiter_agent(query: str, location: str) -> dict:
    return _board_agent("ZipRecruiter", query, location)


def _board_agent(board: str, query: str, location: str) -> dict:
    statuses = jobsearch_agent.source_statuses()
    info = statuses.get(board, {})
    if info.get("status") != "live":
        return {"agent": f"{board} Job Search Agent", "source": board,
                "status": "unavailable",
                "detail": info.get("detail", "Source unavailable."),
                "results": []}
    try:
        results = _search_board(board, query, location)
    except Exception as exc:  # provider failure: clean empty, never a crash
        return {"agent": f"{board} Job Search Agent", "source": board,
                "status": "unavailable",
                "detail": f"Search failed ({type(exc).__name__}).",
                "results": []}
    return {"agent": f"{board} Job Search Agent", "source": board,
            "status": "live",
            "detail": f"Found {len(results)} result(s).",
            "results": results}


def _dice_agent(query: str, location: str) -> dict:
    return {"agent": "Dice Job Search Agent", "source": "Dice",
            "status": "unavailable",
            "detail": "Dice has no public official API, so it cannot be "
                      "searched. Use the job-link paste as a fallback.",
            "results": []}


def _portal_agent(query: str, location: str) -> dict:
    """Company career portals: Adzuna results (which redirect to the
    employer's own posting) plus any aggregator result whose apply
    link is a known ATS host. Nothing is fabricated: with no provider
    key the agent reports unavailable and returns nothing."""
    statuses = jobsearch_agent.source_statuses()
    if (statuses.get("Adzuna", {}).get("status") != "live"
            and statuses.get("LinkedIn", {}).get("status") != "live"):
        return {"agent": "Company Career Portal Agent", "source": "Portal",
                "status": "unavailable",
                "detail": "No job-board key is set, so no portal listings "
                          "can be fetched.",
                "results": []}
    results: list[dict] = []
    try:
        results.extend(jobsearch_agent._adzuna_search(query, location, 10))
        for item in jobsearch_agent._jsearch_search(query, location, 10):
            if _is_portal_url(item.get("url") or ""):
                results.append(dict(item, source="Portal"))
    except Exception as exc:
        return {"agent": "Company Career Portal Agent", "source": "Portal",
                "status": "unavailable",
                "detail": f"Search failed ({type(exc).__name__}).",
                "results": []}
    return {"agent": "Company Career Portal Agent", "source": "Portal",
            "status": "live" if results else "unavailable",
            "detail": (f"Found {len(results)} direct-employer result(s)."
                       if results else
                       "No direct-employer results for this search."),
            "results": results}


_SEARCH_AGENTS = (
    _linkedin_agent, _indeed_agent, _glassdoor_agent,
    _ziprecruiter_agent, _dice_agent, _portal_agent,
)


def _verify_jobs(results: list, roles: list) -> tuple[list, dict]:
    """Verification/QC agent: dedupe, validate links, check the title
    against the user's preferred roles. Returns (kept, report)."""
    seen: set[tuple[str, str, str]] = set()
    kept: list[dict] = []
    removed_duplicates = 0
    removed_invalid = 0
    removed_off_role = 0
    role_words = set()
    for role in roles or []:
        for word in role.lower().split():
            if len(word) > 3:
                role_words.add(word)
    for job in results:
        key = ((job.get("title") or "").strip().lower(),
               (job.get("company") or "").strip().lower(),
               (job.get("url") or "").strip().lower())
        if key in seen:
            removed_duplicates += 1
            continue
        seen.add(key)
        url = (job.get("url") or "").strip()
        if not url or not _is_valid_url(url):
            removed_invalid += 1
            continue
        if role_words:
            title_words = set(
                w for w in (job.get("title") or "").lower().split()
                if len(w) > 3)
            if not (title_words & role_words):
                removed_off_role += 1
                continue
        kept.append(job)
    report = {
        "checked": len(results),
        "kept": len(kept),
        "removed_duplicates": removed_duplicates,
        "removed_invalid_links": removed_invalid,
        "removed_off_role": removed_off_role,
    }
    return kept, report


def _match_jobs(results: list, resume_text: str, parsed: dict) -> list:
    """Resume Matching agent: weighted score + breakdown per job."""
    scored = []
    for job in results:
        description = job.get("snippet") or job.get("title") or ""
        extracted = jobs_agent.extract_job(description, url=job.get("url"))
        match = matcher_agent.match_resume_job(resume_text, parsed, extracted)
        scored.append({
            **job,
            "match": match,
            "match_score": match["score"],
            "match_category": match["category"],
            "matching_skills": match["matching_skills"],
            "missing_skills": match["missing_skills"],
            "apply_url": job.get("url"),
        })
    return scored


def _parse_posted_at(value) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


def apply_filters(results: list, filters: dict | None) -> list:
    """Filter + sort discovery results. Pure function, no I/O.

    Filters: role (substring of title), location, employment_type,
    work_arrangement, min_match, source, posted_after (ISO date).
    Sort: "match" (highest score first, default) or "recent".
    """
    filters = filters or {}
    out = list(results)
    role = (filters.get("role") or "").strip().lower()
    if role:
        out = [r for r in out if role in (r.get("title") or "").lower()]
    location = (filters.get("location") or "").strip().lower()
    if location:
        out = [r for r in out if location in (r.get("location") or "").lower()]
    emp_type = (filters.get("employment_type") or "").strip().lower()
    if emp_type:
        out = [r for r in out
               if emp_type in ((r.get("employment_type") or "").lower()
                               or "not listed")]
    arrangement = (filters.get("work_arrangement") or "").strip().lower()
    if arrangement:
        out = [r for r in out
               if arrangement == (r.get("work_arrangement") or "").lower()]
    min_match = filters.get("min_match")
    if min_match is not None:
        try:
            threshold = float(min_match)
            out = [r for r in out if (r.get("match_score") or 0) >= threshold]
        except (TypeError, ValueError):
            pass
    source = (filters.get("source") or "").strip().lower()
    if source:
        out = [r for r in out if source == (r.get("source") or "").lower()]
    posted_after = (filters.get("posted_after") or "").strip()
    if posted_after:
        try:
            cutoff = datetime.fromisoformat(posted_after)
            if cutoff.tzinfo is None:
                cutoff = cutoff.replace(tzinfo=timezone.utc)
            out = [r for r in out
                   if (_parse_posted_at(r.get("posted_at")) or cutoff) >= cutoff]
        except ValueError:
            pass
    sort = (filters.get("sort") or "match").strip().lower()
    if sort == "recent":
        out.sort(key=lambda r: _parse_posted_at(r.get("posted_at"))
                 or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    else:
        out.sort(key=lambda r: r.get("match_score") or 0, reverse=True)
    return out


def run_discovery(resume_text: str, parsed: dict, prefs: dict,
                  filters: dict | None = None,
                  query_role: str | None = None) -> dict:
    """Orchestrator: fan the search out by role, in parallel, then
    verify and score. Raises ValueError when there is no resume or
    no preferred role to search for. ``query_role`` (the dashboard
    role tab) picks which preferred role the search is run for;
    without it the first preferred role is used."""
    if not (resume_text or "").strip():
        raise ValueError("Upload a resume first — discovery scores jobs "
                         "against your resume.")
    roles = list(prefs.get("roles") or [])
    if not roles:
        raise ValueError("Add at least one preferred job role in "
                         "onboarding before searching.")
    locations = list(prefs.get("locations") or [])
    location = locations[0] if locations else ""
    query = (query_role or "").strip() or roles[0]

    # Independent search agents run in parallel.
    agent_reports: list[dict] = []
    all_results: list[dict] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(agent, query, location)
                   for agent in _SEARCH_AGENTS]
        for future in futures:
            report = future.result()
            agent_reports.append(report)
            all_results.extend(report["results"])

    sources = {
        r["source"]: {"status": r["status"], "detail": r["detail"]}
        for r in agent_reports
    }

    kept, verification = _verify_jobs(all_results, roles)
    scored = _match_jobs(kept, resume_text, parsed)
    filtered = apply_filters(scored, filters)
    return {
        "results": filtered,
        "total_found": len(all_results),
        "roles": roles,
        "searched_role": query,
        "sources": sources,
        "verification": verification,
        "searched_at": datetime.now(timezone.utc).isoformat(),
        "note": "Scores are estimated compatibility, not guaranteed "
                "ATS scores or hiring probabilities.",
    }
