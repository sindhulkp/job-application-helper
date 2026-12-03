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
      resume.py      # parse resume text -> skills/experience/education
      jobs.py        # extract JD; fetch URL -> posting text
      matcher.py     # score + gaps + evidence
      ats.py         # ATS tips
      tailor.py      # tailored CV (never invent facts)
      cover.py       # cover letter
    static/
      index.html     # single-page app
      app.js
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
      created_at TEXT NOT NULL)
sessions(id INTEGER PK, user_id INTEGER NOT NULL, token_hash TEXT NOT NULL,
         created_at TEXT NOT NULL, expires_at TEXT NOT NULL)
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
- `POST /api/auth/signup` `{email, password}` -> `{"id", "email"}` (201; also logs in)
- `POST /api/auth/login` `{email, password}` -> `{"id", "email"}` (sets session cookie)
- `POST /api/auth/logout` -> `{"ok": true}` (clears cookie + session row)
- `GET /api/auth/me` -> `{"id", "email"}` or 401
- `POST /api/resumes` multipart: `file` (PDF/.txt, max 5 MB) OR form field `text` -> resume object with `parsed` (see below)
- `GET /api/resumes` -> list (mine only); `GET /api/resumes/{id}`; `DELETE /api/resumes/{id}`
- `POST /api/jobs` `{title?, company?, description?, url?}` (description or url required) -> job object with `extracted`
- `GET /api/jobs`; `GET /api/jobs/{id}`; `DELETE /api/jobs/{id}`
- `POST /api/match` `{resume_id, job_id}` -> `{score, gaps[], strengths[], evidence: [{requirement, resume_lines[]}]}` (also saved to analyses)
- `POST /api/ats` `{resume_id, job_id}` -> `{tips[]}` (each tip: `{title, detail}`)
- `POST /api/tailor` `{resume_id, job_id}` -> `{tailored_cv, changes[]}`
- `POST /api/cover-letter` `{resume_id, job_id}` -> `{letter}`
- `GET /api/applications` (optional `?status=` filter); `POST /api/applications` `{job_id?, resume_id?, status, deadline?, notes?}`; `PATCH /api/applications/{id}`; `DELETE /api/applications/{id}`
- Errors: JSON `{"detail": "..."}` with proper status codes (400 bad input, 401 no session, 403 not yours, 404 missing, 413 file too big).

Parsed resume shape (`parsed`):
`{"skills": [...], "experience": [{"title","company","dates","bullets":[...]}], "education": [...], "summary": "..."}`
Extracted JD shape (`extracted`):
`{"requirements": [...], "must_haves": [...], "keywords": [...], "summary": "..."}`

## Auth details
- Passwords: bcrypt, cost 12. Never store or log plaintext.
- Sessions: on login create a random token (`secrets.token_urlsafe(32)`),
  store only its SHA-256 in `sessions`, set cookie `session=<token>`,
  httpOnly, SameSite=Lax, 7-day expiry. `get_current_user` dependency
  reads the cookie, hashes it, looks up the session, returns the user.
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
  With no provider key set, search returns clearly-labelled sample
  listings (mock mode for jobs).
- No scraping of login-walled pages. No bypassing bot walls, logins, or
  ToS restrictions. LinkedIn and Indeed block direct scraping — the code
  comments and docs say so honestly. The job-link paste input is the
  always-working fallback: paste any job URL and the app fetches and
  parses the posting text where the page allows it, or the user pastes
  the description text manually.
- `app/agents/jobsearch.py` holds the provider layer: one function per
  provider behind a common `search_jobs(query, location, filters)`
  shape that returns normalised results
  `{title, company, location, salary, url, source, snippet}`. A
  provider failure is a clean empty result for that board, never a crash.
- New endpoint: `GET /api/jobs/search?q=&location=&source=` (session
  required) -> `{results: [...], sources: {board: "live"|"sample"|"unavailable"}}`.
  Saving a search result as a job reuses `POST /api/jobs`.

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
- Uploads: 5 MB cap, PDF or plain text only, filename sanitised.
- URL fetch: 10 s timeout, 1 MB cap, only http/https, follow at most 3
  redirects, strip tags/scripts to plain text.
- Per-user isolation on every query (see data model).
- No `eval`/`exec` on user input. No shell calls with user input.
