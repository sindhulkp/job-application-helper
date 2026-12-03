# Job Application Helper — Backlog

Source: Instagram project card by theaiquestcouple (difficulty 3/5).
Problem: "Build a job application helper that matches your resume to jobs,
improves your CV, and drafts tailored applications."
Inputs: Resume, Job descriptions, Job links.
Outputs: ATS tips, Tailored CV, Cover letter, Apply tracker.
Best for: job seekers, students, career switchers who want to send better
applications in less time.

Stack: Python + FastAPI, SQLite, plain HTML/JS (no build step), Docker +
render.yaml for Render. LLM: Google Gemini via its OpenAI-compatible
endpoint (gemini-3-flash-preview), key from env var `LLM_API_KEY` only,
with a clearly-labelled mock mode when no key is set.

## Epics and stories

### E1 — Accounts & security (S1)
- [ ] US1 Sign up with email + password (bcrypt, cost 12); log in; log out; session cookie (httpOnly, SameSite=Lax).
- [ ] US2 A user only ever sees their own resumes, jobs, analyses, applications. Every query filters by the session user. Proven by an isolation test.
- [ ] US3 Upload size limit 5 MB; only PDF or plain text accepted; anything else rejected with a clear error.

### E2 — Resume (S1)
- [ ] US4 Upload a resume as PDF (text extracted server-side) or paste text. Extract skills, experience, education, and a short summary. Store raw text + parsed JSON.
- [ ] US5 List my resumes, view one, delete one.

### E3 — Job intake (S2)
- [ ] US6 Paste a job description; extract requirements, must-haves, keywords, and a summary.
- [ ] US7 Give a job link; fetch the page and extract the posting text (timeout 10s, size cap, plain-text extraction; failures reported clearly, never a crash).
- [ ] US8 List my jobs, view one, delete one.

### E4 — Matching & ATS (S2)
- [ ] US9 Match score 0–100 for a resume vs a job, plus gaps and evidence (which resume lines support which requirement).
- [ ] US10 ATS tips specific to this resume vs this job (keywords missing, format, length, action verbs).

### E5 — Tailored documents (S3)
- [ ] US11 Tailored CV: same facts as the original resume, reworded and reordered for this job. Never invent experience, employers, dates or skills.
- [ ] US12 Tailored cover letter draft for this resume + job.

### E6 — Apply tracker (S4)
- [ ] US13 CRUD tracker entries: status applied / interviewing / offer / rejected, deadline, notes. Linked to a job and optionally a resume.
- [ ] US14 Tracker list with status filter.

### E7 — Frontend (S1 shell, S4 polish)
- [ ] US15 Single-page static app (plain HTML/JS, no build step): sign up / log in, upload resume, add job (paste or link), run match, see ATS tips, get tailored CV + cover letter, tracker board.
- [ ] US16 Every screen shows whether the app is in live-AI or mock mode.
- [ ] US20 Visible pipeline: the app shows the agentic flow as steps (resume parsed → job analyzed → match scored with gaps and evidence → tailored CV → cover letter → tracker), each step openable to inspect its inputs and outputs. A step that cannot be inspected is not done.

### E9 — Seed demo data (S4)
- [ ] US21 "Load demo data" action that adds a demo resume and 2–3 real job postings to the signed-in user's own account only. The demo resume is based on a real data-analyst profile (roles, skills, education) with contact details removed — never a real person's phone, email, or address. Demo jobs are real public postings of the kind she applies to. All demo data is labelled "Demo data". No lorem ipsum anywhere.

### E10 — Build notes (every sprint)
- [ ] US22 BUILD-NOTES.md in the repo root is updated every sprint: use case → final output → architecture → agentic flow step by step → key concepts → how to run/demo. Plain words, no code, truthful about what is actually implemented — never describe a feature that is not built.

### E11 — No branding, built like a human built it (every sprint)
- [ ] US23 No Muse logo, name, or "built by Muse / built with AI" mention anywhere in the app UI, footer, about page, README, docs, or repo. Code, structure, naming, comments, and docs read like a human developer's own project (hers): natural, purposeful organisation; comments only where they genuinely help; her name (Sindhuja Lakkapally, sindhulkp) as author/owner wherever authorship appears; no generic AI tells, no placeholder-perfect boilerplate, no "as an AI" phrasing. Demo data is realistic human data, not synthetic filler. Checked at every sprint, including a repo-wide grep before each push.

### E12 — Realistic product (every sprint, verified in S4)
- [ ] US24 The finished product feels like a real, working product, not a demo or a toy. Realistic UI (clean, believable, daily-use quality); realistic data throughout (real-style postings with believable companies, roles, salaries, requirements; a realistic resume, not placeholder text); realistic behaviour (every button does what it says, every flow works end to end, no dead ends, no fake spinners). Seed demo content is drawn from her real job-search world (data analyst / BI roles, real companies she applies to). Anything not fully real yet is labelled honestly in the UI instead of faked.

### E13 — Multi-source job ingestion (S2)
- [ ] US25 Search jobs across LinkedIn, Indeed, Glassdoor, Dice, and ZipRecruiter from inside the app (keyword + location + filters), with each result labelled by its source board.
- [ ] US26 Use legitimate access only: official APIs or feeds (for example Adzuna's free-tier API or a jobs aggregator API such as JSearch that covers LinkedIn/Indeed/Glassdoor/ZipRecruiter; Dice's API where available). API keys come from env vars only, never committed, never hardcoded.
- [ ] US27 No scraping of login-walled pages; no bypassing bot walls, logins, or ToS restrictions. LinkedIn and Indeed block direct scraping — say so honestly in code comments and docs, and do not pretend otherwise.
- [ ] US28 The job-link paste input is the always-working fallback: a user pastes any job URL and the app fetches/parses the posting text where the page allows it, or lets them paste the description text manually.
- [ ] US29 Seed the demo with realistic listings that look like they came from those boards (labelled as sample data), so the tracker and matching flow feel real before any API key is added.

### E8 — Quality, packaging, deploy (S4)
- [ ] US17 pytest suite: matching logic, auth isolation (user A cannot see user B's data), mock-mode end-to-end flow. All green before done.
- [ ] US18 Dockerfile + render.yaml so Render can deploy it (sunshine deploys it herself — see README).
- [ ] US19 README: what it is, how to run locally, how to deploy on Render, how to set the Gemini key, mock vs live mode.

## Non-goals (do not build)
- Actually submitting applications to job boards.
- Scraping job boards at scale; link fetch is one posting page at a time.
- Admin panel, roles, or sharing data between users.
- Backdating commits or faking history.
