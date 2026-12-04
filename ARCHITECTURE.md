# Job Application Helper — Architecture

Fixed in S0. Later sprints build against this contract; change it only by
updating this file and the sprints that depend on it.

## Stack
- Python 3.12, FastAPI + Uvicorn, SQLite via the standard-library
  `sqlite3` module (no ORM — keep dependencies minimal).
- Plain HTML/JS frontend in `app/static/` (no build step, no framework).
- LLM: Google Gemini through its OpenAI-compatible endpoint.
  Base URL `https://generativelanguage.googleapis.com/v1beta/openai/`,
  model `gemini-3-flash-preview` (env overrides `LLM_BASE_URL`,
  `LLM_MODEL`). Key from env var `LLM_API_KEY` ONLY — never in code,
  never in the repo, never in logs.
- Mock mode: when `LLM_API_KEY` is unset, all agent endpoints use a
  deterministic template/rule-based implementation so the demo works
  without a key. The UI must show a visible "Mock mode" banner, and
  `GET /health` reports `{"ok": true, "llm": "live"|"mock"}`.

## Layout
```
job-application-helper/
  app/
    main.py          # FastAPI app, route wiring, static files, /health
    db.py            # sqlite connection, schema creation, per-user helpers
    auth.py          # signup/login, bcrypt, session cookie, current-user dep
    llm.py           # complete(system, user, json_mode) -> str; live vs mock
    agents/
      __init__.py
      resume.py      # parse resume text -> skills/experience/education/certifications/projects
      jobs.py        # extract JD; fetch URL -> posting text
      jobsearch.py   # Adzuna + JSearch provider layer, per-source statuses
      discovery.py   # Sprint 5: orchestrator + search/matching/verification agents
      matcher.py     # weighted explainable score + gaps + evidence
      ats.py         # ATS tips
      tailor.py      # tailored CV (never invent facts)
      cover.py       # cover letter
    static/
      index.html     # single-page app
      app.js         # pipeline views (resumes, jobs, match, ATS, tailor, cover, tracker)
      sprint5.js     # Sprint 5: auth tabs/recovery, onboarding, dashboard, profile
      styles.css
  tests/             # pytest
  scripts/
    run_local.py     # local dev only: vault pattern (see below), NOT used on Render
  requirements.txt
  Dockerfile
  render.yaml
  BACKLOG.md SPRINTS.md ARCHITECTURE.md README.md
```

## Data model (SQLite, file `data/app.db`, created on first run)
```sql
users(id INTEGER PK, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
      full_name TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)
sessions(id INTEGER PK, user_id INTEGER NOT NULL, token_hash TEXT NOT NULL,
         created_at TEXT NOT NULL, expires_at TEXT NOT NULL)
password_resets(id INTEGER PK, user_id INTEGER NOT NULL,
         token_hash TEXT NOT NULL, created_at TEXT NOT NULL,
         expires_at TEXT NOT NULL, used_at TEXT)
onboarding(user_id INTEGER PK, locations_json TEXT NOT NULL DEFAULT '[]',
         work_arrangements_json TEXT NOT NULL DEFAULT '[]',
         employment_types_json TEXT NOT NULL DEFAULT '[]',
         roles_json TEXT NOT NULL DEFAULT '[]',
         completed INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)
resumes(id INTEGER PK, user_id INTEGER NOT NULL, filename TEXT NOT NULL,
        raw_text TEXT NOT NULL, parsed_json TEXT NOT NULL, created_at TEXT NOT NULL)
jobs(id INTEGER PK, user_id INTEGER NOT NULL, title TEXT, company TEXT,
     url TEXT, description TEXT NOT NULL, extracted_json TEXT NOT NULL,
     created_at TEXT NOT NULL)
analyses(id INTEGER PK, user_id INTEGER NOT NULL, resume_id INTEGER,
         job_id INTEGER, kind TEXT NOT NULL, -- match|ats|tailored_cv|cover_letter
         result_json TEXT NOT NULL, created_at TEXT NOT NULL)
applications(id INTEGER PK, user_id INTEGER NOT NULL, job_id INTEGER,
             resume_id INTEGER, status TEXT NOT NULL, -- applied|interviewing|offer|rejected
             deadline TEXT, notes TEXT, created_at TEXT NOT NULL,
             updated_at TEXT NOT NULL)
```
Every query on user-owned tables MUST include `WHERE user_id = ?` with
the session user's id. No exceptions. The isolation test proves it.

## API contract (all `/api/*` need a session except auth + /health)
- `GET /health` -> `{"ok": true, "llm": "live"|"mock"}`
- `POST /api/auth/signup` `{full_name, email, password, confirm_password}` -> `{"id", "email", "full_name"}` (201; also logs in). Password minimum 8 characters; passwords must match.
- `POST /api/auth/login` `{email, password}` -> `{"id", "email", "full_name"}` (sets session cookie)
- `POST /api/auth/logout` -> `{"ok": true}` (clears cookie + session row)
- `GET /api/auth/me` -> `{"id", "email", "full_name"}` or 401
- `POST /api/auth/forgot-password` `{email}` -> `{"ok": true}` always (never reveals whether the email is registered). No email service exists: the reset token is only returned in the response when `APP_RESET_TOKEN_IN_RESPONSE=1` (dev only, off by default).
- `POST /api/auth/reset-password` `{token, password, confirm_password}` -> `{"ok": true}`; token is single-use, 1-hour expiry; all sessions are revoked.
- `GET /api/profile` -> `{"id", "email", "full_name", "onboarding": {...}}`; `PATCH /api/profile` `{full_name?, email?}` -> updated public user; `DELETE /api/account` -> `{"ok": true}` (deletes the user and every row they own; clears the session)
- `GET /api/onboarding` -> `{locations[], work_arrangements[], employment_types[], roles[], completed}`; `PUT /api/onboarding` same shape -> saved prefs (locations/roles free text, max 10 each; arrangements and employment types validated against the allowed sets)
- `GET /api/onboarding/role-suggestions?employment_types=Full-time,Internship` -> `{suggestions[]}` (per-type suggestions, e.g. Full-time: Agentic AI Engineer, Prompt Engineer, AI Engineer; Internship: AI Intern, Machine Learning Intern; Contract: AI Developer, Python Developer)
- `POST /api/discover` `{role?, location?, employment_type?, work_arrangement?, min_match?, source?, posted_after?, sort?}` -> `{results: [...], total_found, roles[], searched_role, sources: {name: {status, detail}}, verification: {checked, kept, removed_duplicates, removed_invalid_links, removed_off_role}, searched_at, note}`. Each result is a normalised job plus `match` (full weighted result), `match_score`, `match_category`, `matching_skills[]`, `missing_skills[]`, `apply_url`.
- `POST /api/resumes` multipart: `file` (PDF/.docx/.txt, max 5 MB) OR form field `text` -> resume object with `parsed` (see below)
- `GET /api/resumes` -> list (mine only); `GET /api/resumes/{id}`; `DELETE /api/resumes/{id}`
- `POST /api/jobs` `{title?, company?, description?, url?}` (description or url required) -> job object with `extracted`
- `GET /api/jobs`; `GET /api/jobs/{id}`; `DELETE /api/jobs/{id}`
- `GET /api/jobs/search?q=&location=&source=` -> `{results: [...], sources: {board: "live"|"unavailable"}, source_details: {board: {status, detail}}}`. With no provider key, results are empty — search never returns sample or invented listings.
- `POST /api/match` `{resume_id, job_id}` -> `{score, category, components: {skills, experience, responsibilities, education, preferred}, matching_skills[], missing_skills[], gaps[], strengths[], evidence: [{requirement, resume_lines[]}], explanation, score_note}` (also saved to analyses)
- `POST /api/ats` `{resume_id, job_id}` -> `{tips[]}` (each tip: `{title, detail}`)
- `POST /api/tailor` `{resume_id, job_id}` -> `{tailored_cv, changes[]}`
- `POST /api/cover-letter` `{resume_id, job_id}` -> `{letter}`
- `GET /api/applications` (optional `?status=` filter); `POST /api/applications` `{job_id?, resume_id?, status, deadline?, notes?}`; `PATCH /api/applications/{id}`; `DELETE /api/applications/{id}`
- Errors: JSON `{"detail": "..."}` with proper status codes (400 bad input, 401 no session, 403 not yours, 404 missing, 413 file too big).

Parsed resume shape (`parsed`):
`{"skills": [...], "experience": [{"title","company","dates","bullets":[...]}], "education": [...], "certifications": [...], "projects": [...], "summary": "..."}`
Extracted JD shape (`extracted`):
`{"requirements": [...], "must_haves": [...], "keywords": [...], "summary": "..."}`

## Weighted match scoring (Sprint 5)
The matcher is rule-based and deterministic in both modes, so the
score is explainable: it is computed from the actual resume text and
the extracted job requirements, never from a random number and never
from an LLM guess. Weights: skills 40%, relevant experience 25%,
responsibilities alignment 20%, education + certifications 10%,
additional preferred qualifications 5%. Each component is a 0–100
coverage figure; the result carries the per-component breakdown, the
matching/missing skills, and a short explanation of how the score
was calculated. Categories: 90–100 Excellent, 80–89 Strong, 70–79
Good, 60–69 Moderate, below 60 Low. Scores are labelled as estimated
compatibility, not guaranteed ATS scores or hiring probabilities.
The LLM is not used for scoring; it is used for prose (tailored CV,
cover letter) where its output is validated against resume facts.

## Auth details
- Passwords: bcrypt, cost 12. Never store or log plaintext.
  Minimum length 8 characters; sign-up requires a matching
  confirmation password.
- Sessions: on login create a random token (`secrets.token_urlsafe(32)`),
  store only its SHA-256 in `sessions`, set cookie `session=<token>`,
  httpOnly, SameSite=Lax, 7-day expiry. `get_current_user` dependency
  reads the cookie, hashes it, looks up the session, returns the user.
- Password recovery: `POST /api/auth/forgot-password` creates a reset
  token (`secrets.token_urlsafe(32)`); only its SHA-256 is stored in
  `password_resets`, with a 1-hour expiry. `POST /api/auth/reset-password`
  consumes it (single-use: the row is marked used, then all reset rows
  for that user are deleted) and revokes every session. There is NO
  email service in the app, so no reset email can be sent: without
  SMTP the flow is dev/demo only. The token is returned in the
  forgot-password response ONLY when `APP_RESET_TOKEN_IN_RESPONSE=1`
  is set (off by default, local dev only). Tokens are never logged
  and never stored in plain text.
- Account deletion: `DELETE /api/account` deletes the user and every
  row they own (sessions, resets, onboarding, resumes, jobs, analyses,
  applications) and clears the session cookie.
- All timestamps UTC ISO strings.

## LLM client interface (`app/llm.py`)
- `MODE` — `"live"` if `LLM_API_KEY` is set, else `"mock"`.
- `complete(system: str, user: str, json_mode: bool = False) -> str`
  Live: OpenAI client (`base_url` from env), model from env, JSON mode
  requests a JSON object; on any provider error raise a clear
  `LLMError` (do not leak the key in the message). Mock: deterministic
  template output that follows the requested shape (valid JSON when
  `json_mode` is True).
- Agents call `complete()` only — they never touch the HTTP client or
  the key directly. Agents must validate LLM JSON output and fall back
  to a safe default rather than crash.

## Local dev with the vault key (pattern from beginner-research-agent)
`scripts/run_local.py` mirrors that project's `run.py`: it asks authd
for the registered `custom.gemini` credential, holds the surrogate in
memory only, sets `LLM_API_KEY`, then starts uvicorn. Read
`~/workspace/agentic-ai-projects/beginner-research-agent/run.py` and
`~/workspace/custom-connectors/custom.gemini/CONNECTOR.md` before using
it. Never paste a key into chat, a file, or a command argument.
On Render the key is set in the dashboard as an env var; `run_local.py`
is never used there.

## Product uniqueness: a visible pipeline, not a black box
- The app must show the agentic flow as steps — resume parsed → job
  analyzed → match scored with gaps and evidence → tailored CV →
  cover letter → tracker — and each step must be openable to inspect
  its inputs and outputs. The `analyses` table already stores every
  step's result; the frontend reads it back. A step that cannot be
  inspected is not done.
- No feature that only pretends to work. Mock mode is honest and
  labelled; nothing is faked as live AI.

## Seed demo data
- `POST /api/demo/seed` (session required) inserts demo data into the
  signed-in user's account ONLY: one demo resume + 2–3 demo jobs.
- The demo resume is based on a real data-analyst profile (roles,
  skills, education) with all contact details removed — never a real
  person's phone, email, or address in the repo.
- Demo jobs are real public postings of the kind she applies to. All
  demo rows are labelled "Demo data" in the UI. No lorem ipsum anywhere.

## Realistic product — it must feel real, not a demo or a toy
- **Realistic UI:** clean and believable, like a product someone would
  use daily. No toy styling, no joke copy.
- **Realistic data:** real-style job postings with believable companies,
  roles, salaries, and requirements; a realistic resume, not placeholder
  text. Seed demo content is drawn from her real job-search world —
  data analyst / BI roles and real companies she applies to. Prefer
  real public postings with their real figures where known (for example
  the NEORSD Business Intelligence Developer I posting, Cleveland,
  $72,700–$90,875); anything modelled rather than copied is realistic
  and labelled "Demo data". Never lorem ipsum, never invented employers
  presented as real.
- **Realistic behaviour:** every button does what it says; every flow
  works end to end; no dead ends; no fake loading spinners that lead
  nowhere. A feature that is not built yet is labelled as coming, not
  faked as working.
- **Honest labelling:** if any part cannot be fully real yet (mock
  mode, demo data, a step not yet built), the UI says so plainly
  instead of faking it.

## Multi-source job ingestion (S2)
- Search across LinkedIn, Indeed, Glassdoor, Dice, and ZipRecruiter
  from inside the app (keyword + location + filters). Each result is
  labelled by its source board.
- Legitimate access only: official APIs or feeds. Expected providers:
  Adzuna (free tier) and/or a jobs aggregator API such as JSearch
  (covers LinkedIn/Indeed/Glassdoor/ZipRecruiter); Dice's API where
  available. The S2 worker verifies what each provider actually offers
  and reports any source with no usable open access, with its fallback.
- API keys come from env vars only (`ADZUNA_APP_ID` / `ADZUNA_APP_KEY`,
  `JSEARCH_API_KEY`, or similar), never committed, never hardcoded.
  With no provider key set, search returns an empty result list and
  every source reports "unavailable" with a plain-words reason —
  search never returns sample or invented listings. (Sprint 5
  changed this from the S2 behaviour, which returned sample
  listings; the only sample data left in the app is the clearly
  labelled demo seed, which is never mixed into search results.)
- No scraping of login-walled pages. No bypassing bot walls, logins, or
  ToS restrictions. LinkedIn and Indeed block direct scraping — the code
  comments and docs say so honestly. The job-link paste input is the
  always-working fallback: paste any job URL and the app fetches and
  parses the posting text where the page allows it, or the user pastes
  the description text manually.
- `app/agents/jobsearch.py` holds the provider layer: one function per
  provider behind a common `search_jobs(query, location, filters)`
  shape that returns normalised results
  `{title, company, location, salary, url, source, snippet, posted_at,
  employment_type, work_arrangement}`. A provider failure is a clean
  empty result for that board, never a crash. `source_statuses()`
  reports each board as live/unavailable with a reason.
- New endpoint: `GET /api/jobs/search?q=&location=&source=` (session
  required) -> `{results: [...], sources: {board: "live"|"unavailable"},
  source_details: {board: {status, detail}}}`.
  Saving a search result as a job reuses `POST /api/jobs`.

## Multi-agent discovery (Sprint 5)
- `app/agents/discovery.py` — one module, one agent per job:
  - **Orchestrator** (`run_discovery`): loads the user's latest
    resume + saved onboarding preferences, picks the search role
    (the dashboard role tab, else the first preferred role), fans
    the search out to the search agents in parallel
    (`ThreadPoolExecutor`, 4 workers), then runs verification and
    matching and consolidates the results.
  - **LinkedIn / Indeed / Glassdoor / ZipRecruiter agents**: search
    their board through the JSearch aggregator (the only legitimate
    access). With no JSearch key they report unavailable with a reason.
  - **Dice agent**: always "unavailable" — Dice has no public official
    API and the app does not scrape it.
  - **Company Career Portal agent**: Adzuna results (which redirect
    to the employer's own posting) plus any aggregator result whose
    apply link is a known ATS host (Greenhouse, Lever, Ashby, Workday,
    SmartRecruiters, iCIMS, Taleo). It never guesses a board
    identifier and never fabricates a portal listing.
  - **Resume Matching agent**: the weighted matcher (see above) on
    each verified job.
  - **Verification / QC agent**: dedupes by title+company+link, drops
    listings with a missing or malformed application link, and drops
    listings whose title shares no word with any preferred role.
    Its counts are returned in the response (`verification`).
- `POST /api/discover` (session required) runs the orchestrator for
  the signed-in user. Filters (role, location, employment type, work
  arrangement, minimum match %, source, posted after) and sorting
  (highest match, most recently posted) are applied by the pure
  function `apply_filters` — no I/O, unit-tested on its own.
- The dashboard (frontend) shows one tab per preferred role, the job
  cards with match badge + category + breakdown, matching/missing
  skills, source and posting date, a verified "Apply now" link, and
  the per-source statuses. A "Refresh jobs" button re-runs the
  orchestrator. Empty states explain when a source is unavailable
  instead of showing nothing.

## No Muse branding — the project presents as sunshine's own work
- No Muse logo, name, or "built by Muse / built with AI" mention
  anywhere: not in the app UI, footer, about page, README, docs, or
  repo. The project must read as sunshine's own work.
- Build it like a human built it — like her: natural, purposeful code
  organisation; comments only where they genuinely help; her name
  (Sindhuja Lakkapally, sindhulkp) as the author/owner wherever
  authorship appears; no generic AI tells, no placeholder-perfect
  boilerplate, no "as an AI" phrasing anywhere. Demo data is realistic
  human data, not obviously synthetic filler.
- One unavoidable exception, disclosed here: the local-dev script
  `scripts/run_local.py` imports the vault helper from the system path
  `/opt/muse/skills/...`. That is infrastructure, not branding — the
  script never runs on Render, is never shown in the UI, and the path
  is required for the local vault key exchange. It is the only place
  the word appears in the repo.

## Security rules
- No secrets in code, repo, logs, or error messages.
- Uploads: 5 MB cap, PDF, DOCX, or plain text only, filename sanitised.
- URL fetch: 10 s timeout, 1 MB cap, only http/https, follow at most 3
  redirects, strip tags/scripts to plain text.
- Per-user isolation on every query (see data model).
- No `eval`/`exec` on user input. No shell calls with user input.
