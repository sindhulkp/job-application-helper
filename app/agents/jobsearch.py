"""Multi-source job search: one common shape behind several providers.

Boards covered: LinkedIn, Indeed, Glassdoor, Dice, ZipRecruiter.
Legitimate access only — official APIs or feeds, keys from env vars,
never committed or hardcoded.

- Adzuna (free tier): official API at api.adzuna.com, app_id + app_key
  (ADZUNA_APP_ID / ADZUNA_APP_KEY). GET /jobs/{country}/search/{page}.
  Free tier: 25 requests/min, 250/day, 1,000/week, 2,500/month; sign
  up at developer.adzuna.com. Adzuna is an aggregator: it returns
  salary ranges and a redirect_url to the employer's posting, but only
  a snippet of the description and no per-board source attribution,
  so its results are labelled "Adzuna".
- JSearch (RapidAPI): GET https://jsearch.p.rapidapi.com/search with
  X-RapidAPI-Key (JSEARCH_API_KEY). Free plan: 200 requests/month, no
  card. It aggregates LinkedIn, Indeed, Glassdoor and ZipRecruiter
  (largely via Google for Jobs) and returns a job_publisher field,
  which is what labels each result by its board.
- Dice: there is NO public official API for Dice jobs. Third-party
  scraper services sell Dice data, but they are not official access
  and this app does not use them. Dice is always reported
  "unavailable"; the fallback is the job-link paste.
- LinkedIn and Indeed block direct scraping of their sites (login
  walls, bot detection). They are only reachable here through an
  aggregator API such as JSearch — this app never scrapes them, and
  the code says so honestly.

With no provider key set, search returns an empty result list and
every source reports "unavailable" with a plain-words reason. A
provider failure is a clean empty result for that board, never a
crash, and search never invents listings.
"""

import os
import ssl

import httpx

BOARDS = ["LinkedIn", "Indeed", "Glassdoor", "Dice", "ZipRecruiter"]
SOURCES = BOARDS + ["Adzuna"]

PROVIDER_TIMEOUT = 10.0
RESULTS_PER_SEARCH = 10

_ADZUNA_BASE = "https://api.adzuna.com/v1/api"
_JSEARCH_BASE = "https://jsearch.p.rapidapi.com"


def _http_client() -> httpx.Client:
    # Same construction as llm._client(): the plain httpx default reads
    # proxy env vars, and some runtimes ship a NO_PROXY list with
    # bracketed IPv6 entries that httpx cannot parse, which breaks
    # client construction outright.
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    return httpx.Client(
        proxy=proxy or None,
        trust_env=False,
        timeout=PROVIDER_TIMEOUT,
        verify=ssl.create_default_context(),
    )


def _infer_arrangement(text: str) -> str:
    lowered = (text or "").lower()
    if "remote" in lowered:
        return "Remote"
    if "hybrid" in lowered:
        return "Hybrid"
    return "On-site"


def _normalise(title, company, location, salary, url, source, snippet,
               posted_at=None, employment_type=None,
               work_arrangement=None) -> dict:
    return {
        "title": (title or "").strip() or "Job posting",
        "company": (company or "").strip() or "Company not listed",
        "location": (location or "").strip() or "Location not listed",
        "salary": (salary or "").strip() or "Salary not listed",
        "url": (url or "").strip(),
        "source": source,
        "snippet": (snippet or "").strip(),
        "posted_at": (posted_at or "").strip() or None,
        "employment_type": (employment_type or "").strip() or None,
        "work_arrangement": work_arrangement
        or _infer_arrangement(f"{location} {snippet}"),
    }


def _format_salary(low, high, currency="USD", period="year") -> str:
    def _fmt(value):
        try:
            return f"${int(float(value)):,}"
        except (TypeError, ValueError):
            return None

    low_s, high_s = _fmt(low), _fmt(high)
    if low_s and high_s:
        amount = f"{low_s}–{high_s}"
    elif low_s:
        amount = f"from {low_s}"
    elif high_s:
        amount = f"up to {high_s}"
    else:
        return ""
    suffix = {"year": "a year", "month": "a month", "week": "a week",
              "day": "a day", "hour": "an hour"}.get((period or "").lower(), "")
    return f"{amount} {suffix}".strip()


# --- Adzuna ------------------------------------------------------------------

def _adzuna_search(query: str, location: str, limit: int) -> list:
    app_id = os.environ.get("ADZUNA_APP_ID")
    app_key = os.environ.get("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        return []
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "what": query,
        "results_per_page": limit,
        "content-type": "application/json",
    }
    if location:
        params["where"] = location
    try:
        with _http_client() as client:
            resp = client.get(f"{_ADZUNA_BASE}/jobs/us/search/1", params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return []  # provider failure: clean empty result, never a crash
    results = []
    for item in (data.get("results") or [])[:limit]:
        salary = _format_salary(item.get("salary_min"), item.get("salary_max"))
        if salary and item.get("salary_is_predicted"):
            salary = "Estimated " + salary.lower()
        company = item.get("company") or {}
        loc = item.get("location") or {}
        results.append(_normalise(
            title=item.get("title"),
            company=company.get("display_name"),
            location=loc.get("display_name"),
            salary=salary,
            url=item.get("redirect_url"),
            source="Adzuna",
            snippet=item.get("description"),
            posted_at=item.get("created"),
            employment_type=item.get("contract_type"),
        ))
    return results


# --- JSearch (RapidAPI) ------------------------------------------------------

_PUBLISHER_BOARDS = {
    "linkedin": "LinkedIn",
    "indeed": "Indeed",
    "glassdoor": "Glassdoor",
    "ziprecruiter": "ZipRecruiter",
    "monster": "Monster",
}


def _jsearch_search(query: str, location: str, limit: int) -> list:
    api_key = os.environ.get("JSEARCH_API_KEY")
    if not api_key:
        return []
    text = query
    if location:
        text = f"{query} in {location}" if query else location
    params = {"query": text or "data analyst", "page": 1, "num_pages": 1}
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }
    try:
        with _http_client() as client:
            resp = client.get(f"{_JSEARCH_BASE}/search", params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return []  # provider failure: clean empty result, never a crash
    results = []
    for item in (data.get("data") or [])[:limit]:
        publisher = (item.get("job_publisher") or "").strip()
        source = _PUBLISHER_BOARDS.get(publisher.lower(), publisher or "JSearch")
        salary = _format_salary(
            item.get("job_min_salary"), item.get("job_max_salary"),
            item.get("job_salary_currency"), item.get("job_salary_period"),
        )
        results.append(_normalise(
            title=item.get("job_title"),
            company=item.get("employer_name"),
            location=item.get("job_location") or item.get("job_city"),
            salary=salary,
            url=item.get("job_apply_link"),
            source=source,
            snippet=item.get("job_description"),
            posted_at=item.get("job_posted_at_datetime_utc"),
            employment_type=item.get("job_employment_type"),
            work_arrangement=(
                "Remote" if item.get("job_is_remote") else None
            ),
        ))
    return results


# --- source statuses -------------------------------------------------------
# Sprint 5: search never invents listings. With no provider key, every
# source reports "unavailable" with a plain-words reason and the
# result list is empty. The demo seed (clearly labelled demo data in
# the user's own account) is the only sample data in the app, and it
# is never mixed into search results.

_SOURCE_UNAVAILABLE = {
    "LinkedIn": "No JSearch key set — LinkedIn is only reachable through the JSearch aggregator.",
    "Indeed": "No JSearch key set — Indeed is only reachable through the JSearch aggregator.",
    "Glassdoor": "No JSearch key set — Glassdoor is only reachable through the JSearch aggregator.",
    "Dice": "Dice has no public official API, so it cannot be searched.",
    "ZipRecruiter": "No JSearch key set — ZipRecruiter is only reachable through the JSearch aggregator.",
    "Adzuna": "No Adzuna app id/key set.",
}


def source_statuses() -> dict:
    """Per-source status with a reason: {name: {status, detail}}."""
    has_adzuna = bool(os.environ.get("ADZUNA_APP_ID")
                      and os.environ.get("ADZUNA_APP_KEY"))
    has_jsearch = bool(os.environ.get("JSEARCH_API_KEY"))
    out = {}
    for name in SOURCES:
        if name == "Adzuna":
            available = has_adzuna
        elif name == "Dice":
            available = False
        else:
            available = has_jsearch
        if available:
            out[name] = {"status": "live",
                         "detail": "Provider key is set."}
        else:
            out[name] = {"status": "unavailable",
                         "detail": _SOURCE_UNAVAILABLE[name]}
    return out


# --- public entry point ------------------------------------------------------

def search_jobs(query: str = "", location: str = "", filters: dict | None = None):
    """Search job boards.

    Returns (results, sources): results are normalised dicts
    {title, company, location, salary, url, source, snippet,
    posted_at, employment_type, work_arrangement}; sources maps each
    board (plus Adzuna) to "live" | "unavailable". With no provider
    key set, results are empty — search never returns sample or
    invented listings.
    """
    query = (query or "").strip()
    location = (location or "").strip()
    source_filter = (filters or {}).get("source") or ""
    sources = {name: "unavailable" for name in SOURCES}

    has_adzuna = bool(os.environ.get("ADZUNA_APP_ID")
                      and os.environ.get("ADZUNA_APP_KEY"))
    has_jsearch = bool(os.environ.get("JSEARCH_API_KEY"))

    results = []
    if has_jsearch:
        js_results = _jsearch_search(query, location, RESULTS_PER_SEARCH)
        results.extend(js_results)
        for item in js_results:
            if item["source"] in sources:
                sources[item["source"]] = "live"
    if has_adzuna:
        az_results = _adzuna_search(query, location, RESULTS_PER_SEARCH)
        results.extend(az_results)
        if az_results:
            sources["Adzuna"] = "live"
    # Dice has no public official API, so it stays "unavailable" —
    # the job-link paste is its fallback.

    if source_filter and source_filter.lower() != "all":
        wanted = source_filter.strip()
        results = [r for r in results
                   if r["source"].lower() == wanted.lower()]
    return results, sources
