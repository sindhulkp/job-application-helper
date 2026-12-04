# Job Application Helper

Match your resume to jobs, improve your CV, and draft tailored
applications — with an agentic AI pipeline (resume parser, JD
analyzer, matcher, ATS advisor, CV tailor, cover letter writer) and
an apply tracker. Multi-user: everyone signs up with their own
account and only ever sees their own data.

Built by Sindhuja Lakkapally ([sindhulkp](https://github.com/sindhulkp)).

## What it is

Tailoring an application to each job by hand is slow and repetitive:
read the job description, compare it with your resume, guess what
the hiring software (ATS) wants, rewrite your CV, write a cover
letter, and then try to remember where you applied and what happens
next. This app does that chain of work for you — and it shows you
each step, so you can check the work instead of trusting a black box.

Who it is for: job seekers, students, and career switchers who want
to send better applications in less time.

## How it works — the pipeline, in plain words

One agent does one step, and every step can be opened to inspect
what went in and what came out:

1. **Resume Parser** — upload a resume (PDF, DOCX, or pasted text) and it
   pulls out skills, experience, education, certifications, and projects.
2. **JD Analyzer** — paste a job description or a job link and it
   pulls out requirements, must-haves, keywords, and a summary.
3. **Matcher** — scores one resume against one job (0–100) with an
   explainable weighted breakdown (skills 40%, experience 25%,
   responsibilities 20%, education + certifications 10%, preferred
   qualifications 5%), lists the gaps, the strengths, and the evidence:
   which resume lines support which requirement, quoted word for word.
   Scores are estimated compatibility, not guaranteed ATS scores.
4. **ATS Advisor** — concrete tips for getting past applicant
   tracking software for that exact resume and job (missing
   keywords, format, length, action verbs).
5. **CV Tailor** — rewrites your CV for one job using only the
   facts in the original resume. It never invents experience,
   employers, dates, or skills.
6. **Cover Letter Writer** — a short letter for one resume and job,
   in a professional, friendly, or concise tone, grounded only in
   what the resume shows.
7. **Apply Tracker** — every application with its status (applied,
   interviewing, offer, rejected), deadline, and notes, with a
   status filter.
8. **Discovery (multi-agent search)** — after onboarding (locations,
   Remote/Hybrid/On-site, employment types, preferred roles), an
   Orchestrator searches LinkedIn, Indeed, Glassdoor, ZipRecruiter,
   Dice, and company career portals in parallel, scores each result
   against your resume, and verifies it (no duplicates, working
   application link, title fits a preferred role) before showing it
   on your dashboard, one tab per role, with filters and sorting.

Everything is yours alone: no user can see another user's resumes,
jobs, analyses, or applications.

## Mock mode vs live mode

The app uses Google Gemini (model `gemini-3-flash-preview`) through
its OpenAI-compatible endpoint. The key comes from the `LLM_API_KEY`
environment variable only — never from code or the repo.

- **No key set → mock mode.** The agents answer from built-in
  templates and rules, so the whole demo works without a key. The
  top of the page says "Mock mode" clearly, and `GET /health`
  reports `{"ok": true, "llm": "mock"}`.
- **Key set → live mode.** The same steps call Gemini for real.
  The banner says "Live AI", and `GET /health` reports
  `{"ok": true, "llm": "live"}`.

Nothing is faked as live AI: mock mode is honest and labelled.

## Run it locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 in your browser, sign up, and start.

For live AI locally, set the key before starting the server:

```bash
export LLM_API_KEY=your-gemini-key
uvicorn app.main:app --reload
```

(There is also `scripts/run_local.py`, which fetches the key from
the local secure vault instead of an environment variable. It is
for local development only and is never used on Render.)

Run the tests:

```bash
pytest tests/ -q
```

The suite runs entirely in mock mode against a throwaway database —
no key, no network calls.

## Set the Gemini key

1. Go to [Google AI Studio](https://aistudio.google.com/) and sign
   in with a Google account.
2. Click **Get API key** (or **Create API key**) and copy the key.
3. Locally: `export LLM_API_KEY=<the key>` before starting the
   server. On Render: paste it as the `LLM_API_KEY` environment
   variable in the service dashboard (see below).

The app only needs the key — the model and endpoint already default
to Gemini's OpenAI-compatible endpoint (`gemini-3-flash-preview`).
If you ever need to change them, the `LLM_MODEL` and `LLM_BASE_URL`
environment variables override the defaults.

## Job search — where jobs come from

Jobs enter the app three ways:

1. **Paste a description or a link.** The app fetches the posting
   page where the site allows it, or you paste the description text
   manually. This is the always-working fallback.
2. **Search the boards from inside the app** (keyword + location +
   filters) across LinkedIn, Indeed, Glassdoor, Dice, and
   ZipRecruiter. Each result is labelled by its source board.
3. **Load demo data** (see below).

### Which providers actually work

Only legitimate APIs and feeds are used — no scraping of
login-walled pages, no bypassing bot walls or logins.

- **Adzuna** has a real free tier. Sign up at
  [developer.adzuna.com](https://developer.adzuna.com/) for an app
  id and key, then set `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`. Free
  tier: 25 requests a minute, 250 a day. Adzuna returns a salary
  range and a link to the posting, but only a short snippet of the
  description and no per-board source, so its results are labelled
  "Adzuna".
- **JSearch** (RapidAPI) covers LinkedIn, Indeed, Glassdoor, and
  ZipRecruiter in one call and labels each result with its board.
  Set `JSEARCH_API_KEY`. Free plan: 200 requests a month.
- **LinkedIn, Indeed, Glassdoor, and ZipRecruiter have no direct
  public API of their own** — they are only reachable through an
  aggregator such as JSearch. They also block direct scraping, so
  the app does not try.
- **Dice has no public official API at all.** Dice is always reported
  "unavailable"; the fallback is the job-link paste.

With no provider key set, search returns an empty list and every
source reports "unavailable" with a plain-words reason — search never
returns sample or invented listings. The only sample data in the app
is the clearly-labelled demo seed (see below), which is never mixed
into search results.

## Password recovery

Click **Forgot password?** on the sign-in page and enter your account
email. The app creates a secure reset token (hashed, one hour to use,
single use, and it logs you out everywhere when used).

Honest limit: **there is no email service in this app**, so no reset
email can be sent. The reset flow is dev/demo only unless an email
service is added later. For local development, set
`APP_RESET_TOKEN_IN_RESPONSE=1` before starting the server and the
forgot-password response will include the reset code to paste into
the reset form. That setting is off by default and must never be
turned on in production.

## Demo data

On the Tracker page there is a **Load demo data** button. It adds
to your account only (never anyone else's):

- One demo resume, modelled on a real data-analyst profile (roles,
  skills, education) with all contact details removed.
- Three demo jobs like the ones in a real data-analyst / BI job
  search, including the real NEORSD Business Intelligence Developer
  I posting (Cleveland, OH, $72,700–$90,875). The other two are
  realistic samples modelled on real postings seen on the boards.

Every demo row is labelled **"Demo data"** in the lists. **Remove
demo data** deletes exactly those rows from your account (including
any tracker entries linked to them) and leaves your own data alone.

## Deploy on Render

The repo ships with a `Dockerfile` and a `render.yaml` blueprint.
Deploy it yourself — no code changes needed:

1. Push this repo to GitHub (if it is not there already).
2. Go to [dashboard.render.com](https://dashboard.render.com/) and
   sign in.
3. Click **New +** → **Web Service**.
4. Choose **Build and deploy from a Git repository** → **Next**,
   then connect and select this repo.
5. Under **Runtime**, pick **Docker** (Render reads the
   `Dockerfile`).
6. Name the service `job-application-helper`, leave the plan on
   **Free**, and leave the region as it is.
7. Under **Environment Variables**, click **Add Environment
   Variable**:
   - Key `LLM_API_KEY`, value your Gemini key — for live AI.
     (Skip this to run in mock mode; you can add it later from the
     service's **Environment** tab.)
   - No other variables are needed.
8. Click **Create Web Service**. Render builds the Docker image and
   gives the service a public URL like
   `https://job-application-helper.onrender.com`.
9. Open the URL, sign up, and try it. `/health` should return
   `{"ok": true, "llm": "live"}` with a key set, or `"mock"`
   without one.

(If you prefer, use **New + → Blueprint** instead and point Render
at this repo — it reads `render.yaml` and creates the same service.
The `LLM_API_KEY` is left unset in the blueprint on purpose, so
Render asks you for it; without it the service runs in mock mode.)

## Honest limits

- **Free-tier data resets on redeploy.** The app stores data in a
  SQLite file inside the container, and Render's free tier has no
  persistent disk. Your accounts, resumes, jobs, and tracker entries
  disappear when the service redeploys or restarts. Attaching a
  paid persistent disk (or moving the database to a hosted
  Postgres) would fix that — it is not set up here.
- **The free tier sleeps after about 15 minutes idle** and takes
  roughly a minute to wake up on the next visit.
- **Mock mode is template answers, not AI.** It is labelled as
  such; the matcher, ATS tips, tailored CV, and cover letter in
  mock mode are rule-based, not generated by a model.
- **The app never submits applications for you.** It prepares the
  CV and cover letter; you apply on the job board or company site.
- **Uploads are capped at 5 MB**, PDF, DOCX, or plain text only. Job-link
  fetching times out after 10 seconds and is capped at 1 MB; pages
  that need a login (notably LinkedIn and Indeed) cannot be fetched,
  so paste the description instead.
- **Password reset is dev/demo only without an email service** (see
  above). The reset token is hashed, expires after one hour, and is
  single-use, but no reset email can be sent until an email service
  is configured.

## Project layout

```
app/
  main.py          # FastAPI app, routes, static frontend, /health
  db.py            # SQLite schema + per-user queries
  auth.py          # bcrypt passwords, session cookie, password-reset tokens
  llm.py           # Gemini client (live) / templates (mock)
  agents/          # resume, jobs, jobsearch, discovery, matcher, ats, tailor, cover, demo
  static/          # index.html, app.js, sprint5.js, styles.css (plain HTML/JS)
tests/             # pytest: matcher, isolation, mock-mode e2e, cover-letter regression, sprint5
scripts/
  run_local.py     # local dev only: start with the vault key
requirements.txt
Dockerfile
render.yaml
```

See `ARCHITECTURE.md` for the API contract and data model,
`BACKLOG.md` for the story list, `SPRINTS.md` for the sprint log,
and `BUILD-NOTES.md` for the build story in plain words.
