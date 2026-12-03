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
  and this app does not use them. In live mode Dice is reported
  "unavailable"; the fallback is the job-link paste (US28) and the
  sample listings in mock mode.
- LinkedIn and Indeed block direct scraping of their sites (login
  walls, bot detection). They are only reachable here through an
  aggregator API such as JSearch — this app never scrapes them, and
  the code says so honestly.

With no provider key set, search returns clearly-labelled sample
listings (mock mode for jobs) modelled on real postings. A provider
failure is a clean empty result for that board, never a crash.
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


def _normalise(title, company, location, salary, url, source, snippet) -> dict:
    return {
        "title": (title or "").strip() or "Job posting",
        "company": (company or "").strip() or "Company not listed",
        "location": (location or "").strip() or "Location not listed",
        "salary": (salary or "").strip() or "Salary not listed",
        "url": (url or "").strip(),
        "source": source,
        "snippet": (snippet or "").strip(),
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
        ))
    return results


# --- sample listings (mock mode for jobs) ------------------------------------
# Realistic listings modelled on real public postings of the kind she
# applies to. They are labelled "sample" everywhere they appear; the
# NEORSD figures below are the real figures from that public posting.

_SAMPLE_LISTINGS = [
    {
        "title": "Business Intelligence Developer I",
        "company": "Northeast Ohio Regional Sewer District (NEORSD)",
        "location": "Cleveland, OH (Hybrid)",
        "salary": "$72,700–$90,875 a year",
        "url": "https://www.indeed.com/jobs?q=business+intelligence+developer&l=Cleveland%2C+OH",
        "source": "Indeed",
        "snippet": "Build Power BI dashboards and semantic models, write SQL and ETL for enterprise data, and support reporting for operations and finance teams. Requires 2+ years of BI or data experience, Power BI and DAX, SQL, and ETL tools; Power Apps, Salesforce, and Oracle a plus.",
    },
    {
        "title": "Data Analyst",
        "company": "Progressive Insurance",
        "location": "Cleveland, OH (Remote)",
        "salary": "$65,000–$85,000 a year",
        "url": "https://www.linkedin.com/jobs/search?keywords=Data%20Analyst&location=Cleveland%2C%20OH",
        "source": "LinkedIn",
        "snippet": "Analyze claims and customer data, build Tableau dashboards for business partners, and present findings that shape pricing and product decisions. Requires SQL, Excel, Tableau or Power BI, and strong communication skills.",
    },
    {
        "title": "Business Intelligence Analyst I",
        "company": "TK Elevator",
        "location": "Atlanta, GA (Hybrid)",
        "salary": "$75,000–$95,000 a year",
        "url": "https://www.glassdoor.com/Job/atlanta-business-intelligence-analyst-jobs-SRCH_IL.0,7_IC1155581_KO8,37.htm",
        "source": "Glassdoor",
        "snippet": "Develop BI reports and dashboards, automate recurring reporting with Power BI and SQL, and partner with operations teams on KPI definitions. Requires 2+ years of BI experience, Power BI, DAX, and SQL.",
    },
    {
        "title": "Business Data Analyst",
        "company": "Ringside Talent",
        "location": "Cleveland, OH (On-site)",
        "salary": "$100,000–$120,000 a year",
        "url": "https://www.dice.com/jobs?q=business+data+analyst&location=Cleveland%2C+OH",
        "source": "Dice",
        "snippet": "Support a Cleveland client with data analysis, dashboard builds, and ad-hoc reporting. Requires strong SQL and Python, Power BI or Tableau, and experience turning business questions into analysis. On-site role.",
    },
    {
        "title": "Data Analyst, Fraud Risk",
        "company": "Coinbase",
        "location": "Remote (US)",
        "salary": "$95,000–$125,000 a year",
        "url": "https://www.ziprecruiter.com/Jobs--in-Cleveland,OH?search=data+analyst",
        "source": "ZipRecruiter",
        "snippet": "Analyze fraud risk signals, build executive dashboards, and define KPIs with product and risk partners. Requires SQL, Python, dashboarding in a modern BI tool, and experience with fraud or risk data.",
    },
    {
        "title": "Junior Data Analyst",
        "company": "KeyBank",
        "location": "Cleveland, OH (Hybrid)",
        "salary": "$55,000–$70,000 a year",
        "url": "https://www.indeed.com/jobs?q=junior+data+analyst&l=Cleveland%2C+OH",
        "source": "Indeed",
        "snippet": "Entry-level analyst role supporting the data team: clean and validate data, build Excel and Power BI reports, and document data definitions. Requires SQL, Excel, and a degree in a quantitative field or equivalent experience.",
    },
]


def _sample_listings(query: str, location: str) -> list:
    """Sample listings filtered loosely by query words and location."""
    query_words = [w.lower() for w in (query or "").split() if len(w) > 2]
    location = (location or "").strip().lower()
    out = []
    for item in _SAMPLE_LISTINGS:
        haystack = " ".join(
            [item["title"], item["company"], item["location"], item["snippet"]]
        ).lower()
        if query_words and not any(w in haystack for w in query_words):
            continue
        if location:
            loc_words = [w for w in location.replace(",", " ").split() if len(w) > 2]
            if loc_words and not any(w in item["location"].lower() for w in loc_words):
                continue
        out.append(dict(item))
    return out


# --- public entry point ------------------------------------------------------

def search_jobs(query: str = "", location: str = "", filters: dict | None = None):
    """Search job boards.

    Returns (results, sources): results are normalised dicts
    {title, company, location, salary, url, source, snippet}; sources
    maps each board (plus Adzuna) to "live" | "sample" | "unavailable".
    """
    query = (query or "").strip()
    location = (location or "").strip()
    source_filter = (filters or {}).get("source") or ""
    sources = {name: "unavailable" for name in SOURCES}

    has_adzuna = bool(os.environ.get("ADZUNA_APP_ID")
                      and os.environ.get("ADZUNA_APP_KEY"))
    has_jsearch = bool(os.environ.get("JSEARCH_API_KEY"))

    if not has_adzuna and not has_jsearch:
        # Mock mode for jobs: sample listings, honestly labelled.
        results = _sample_listings(query, location)
        for name in BOARDS:
            sources[name] = "sample"
        sources["Adzuna"] = "unavailable"
    else:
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
        # Dice has no public official API, so in live mode it stays
        # "unavailable" — the job-link paste is its fallback.

    if source_filter and source_filter.lower() != "all":
        wanted = source_filter.strip()
        results = [r for r in results
                   if r["source"].lower() == wanted.lower()]
    return results, sources
