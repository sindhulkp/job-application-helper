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

### E1 — Accounts & security (S1, extended S5)
- [x] US1 Sign up with email + password (bcrypt, cost 12); log in; log out; session cookie (httpOnly, SameSite=Lax). S5: full name on sign-up, minimum 8 characters, confirm password, show/hide password, forgot-password link with secure token-based recovery (hashed token, 1-hour expiry, single-use; dev/demo only without an email service — see README).
- [x] US2 A user only ever sees their own resumes, jobs, analyses, applications. Every query filters by the session user. Proven by an isolation test.
- [x] US3 Upload size limit 5 MB; only PDF, DOCX, or plain text accepted (DOCX added S5); anything else rejected with a clear error.

### E2 — Resume (S1, extended S5)
- [x] US4 Upload a resume as PDF (text extracted server-side) or paste text. Extract skills, experience, education, and a short summary. Store raw text + parsed JSON. S5: DOCX upload added; parser also extracts certifications and projects; a resume can be replaced without creating a new account.
- [x] US5 List my resumes, view one, delete one.

### E3 — Job intake (S2)
- [ ] US6 Paste a job description; extract requirements, must-haves, keywords, and a summary.
- [ ] US7 Give a job link; fetch the page and extract the posting text (timeout 10s, size cap, plain-text extraction; failures reported clearly, never a crash).
- [ ] US8 List my jobs, view one, delete one.

### E4 — Matching & ATS (S2, reworked S5)
- [x] US9 Match score 0–100 for a resume vs a job, plus gaps and evidence (which resume lines support which requirement). S5: explainable weighted score — skills 40%, experience 25%, responsibilities 20%, education + certifications 10%, preferred qualifications 5% — with a per-component breakdown, matching/missing skills, categories (Excellent/Strong/Good/Moderate/Low), and a written explanation; labelled as estimated compatibility, not a guaranteed ATS score.
- [x] US10 ATS tips specific to this resume vs this job (keywords missing, format, length, action verbs).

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
- [x] US29 Seed the demo with realistic listings that look like they came from those boards (labelled as sample data), so the tracker and matching flow feel real before any API key is added. S5 change: search no longer returns sample listings at all — with no key it returns empty results with per-source statuses. The demo seed (clearly labelled "Demo data" in the user's own account) is the only sample data left, and it is never mixed into search results.

### E8 — Quality, packaging, deploy (S4)
- [ ] US17 pytest suite: matching logic, auth isolation (user A cannot see user B's data), mock-mode end-to-end flow. All green before done.
- [ ] US18 Dockerfile + render.yaml so Render can deploy it (sunshine deploys it herself — see README).
- [ ] US19 README: what it is, how to run locally, how to deploy on Render, how to set the Gemini key, mock vs live mode.

### E14 — Sprint 5 enhancements (S5)
- [x] US30 Onboarding: after sign-in, a 4-step flow — resume upload (PDF/DOCX), preferred locations (multiple) + Remote/Hybrid/On-site, employment types (Full-time/Internship/Contract, multi-select), preferred job roles with suggestions that change with the employment types (free text also allowed). All preferences saved per user and prefilled on return; editable later from the Onboarding and Profile sections.
- [x] US31 Multi-agent discovery: an Orchestrator loads the user's resume + preferences, fans the search out to LinkedIn, Indeed, Glassdoor, ZipRecruiter, Dice, and Company Career Portal agents in parallel, then runs Resume Matching and Verification/QC agents and consolidates the results. Legitimate APIs/feeds only (Adzuna, JSearch); Dice always reports unavailable (no public API); no scraping, no fabricated listings.
- [x] US32 Personalized dashboard: one tab per preferred job role; job cards with title, company, location, employment type, work arrangement, posting date when available, description, match score + category + breakdown, matching/missing skills, source, and a verified "Apply now" link. Filters (role, location, employment type, work arrangement, minimum match, source, posting date) and sorting (highest match, most recently posted); "Refresh jobs" re-runs the orchestrator. Loading indicators, meaningful errors, and empty states including "source unavailable".
- [x] US33 Profile management: update full name/email, replace the resume, update preferences, delete a resume, delete the whole account (with confirmation, irreversible), secure logout. Navigation sidebar; responsive layout for desktop, tablet, and mobile; color-coded match percentages.
- [x] US34 Password recovery: forgot-password link, secure token-based reset (hashed token, 1-hour expiry, single-use, sessions revoked). Honest limit documented: there is no email service, so without SMTP the reset link is only available in dev mode (`APP_RESET_TOKEN_IN_RESPONSE=1`); no email service is invented.

## Non-goals (do not build)
- Actually submitting applications to job boards.
- Scraping job boards at scale; link fetch is one posting page at a time.
- Admin panel, roles, or sharing data between users.
- Backdating commits or faking history.
