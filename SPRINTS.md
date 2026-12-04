# Job Application Helper — Sprints

Agile plan. One sprint = one worker handoff. Status is updated here as
each sprint lands. Do not mark a sprint done until its acceptance
criteria are verified (tests green where tests exist).

## S0 — Requirements + architecture + backlog (coordinator)
Status: DONE (2026-12-02)
- BACKLOG.md, SPRINTS.md, ARCHITECTURE.md (API contract + data model + LLM interface)
- requirements.txt (pinned), .gitignore, README skeleton, directory scaffold
- Acceptance: contract is fixed and every later sprint builds against it.

## Sprint rules (apply to every sprint)
- BUILD-NOTES.md updated to record the sprint as built.
- No Muse branding anywhere (US23): repo-wide grep before the sprint
  is marked done; authorship is Sindhuja Lakkapally (sindhulkp).
- Realistic product (US24): every button does what it says, no dead
  ends, no fake spinners; anything not fully real yet is labelled
  honestly in the UI.

## S1 — Auth + resume + profile + LLM client (backend) + frontend shell
Status: DONE (2026-12-02, verified by coordinator)
- FastAPI app, SQLite schema (see ARCHITECTURE.md), bcrypt auth + session cookie
- Resume upload (PDF text extraction) + paste-text, parse to skills/experience/education
- LLM client: live via Gemini OpenAI-compatible endpoint (env `LLM_API_KEY`) + mock mode when unset; `GET /health` reports the mode
- Frontend shell: static pages calling the S0 API contract (signup/login, resume upload/list, mode banner)
- BUILD-NOTES.md updated to record Sprint 1 as built
- Verified by coordinator: mock-mode health, signup/login, resume upload with correct parse (skills, both jobs, education), user B sees empty list and gets 403 on user A's resume, unauthenticated 401, frontend served at `/`. Live mode proven by the worker (one Gemini call via vault: "What is 2 + 2?" → "Four"). One deviation recorded: llm.py builds its httpx client explicitly (VM proxy/CA workaround; behaves like the stock client on Render).

## S2 — JD intake + matching + ATS tips + multi-source job ingestion
Status: DONE (2026-12-02, verified by coordinator)
- Job create by pasted description and by URL fetch (timeout, size cap)
- Multi-source job search (see BACKLOG E13): keyword + location + filters across LinkedIn, Indeed, Glassdoor, Dice, ZipRecruiter via legitimate APIs/feeds only (Adzuna / JSearch-style aggregator); each result labelled by source board; no scraping of login-walled pages; job-link paste stays as the always-working fallback
- Seed demo listings: realistic sample listings that look like they came from those boards, labelled as sample data
- Matcher: score 0–100 + gaps + evidence
- ATS advisor: concrete tips for this resume vs this job
- Pipeline visibility (frontend): the match step shows its inputs and outputs inspectably; match evidence lines cite real resume text
- BUILD-NOTES.md updated to record Sprint 2 as built
- Verified by coordinator: job via paste extracted requirements; search returned sample listings with all five boards "sample" and Adzuna "unavailable" (no key — honest); match score 100 with gaps (Oracle, Salesforce, Power Apps) and evidence quoting real resume lines; ATS tips flagged the missing keywords; user B isolation (empty lists, 403 on A's ids). Provider findings (worker research): LinkedIn/Indeed/Glassdoor/ZipRecruiter have no direct API — only via JSearch aggregator; Dice has no public official API at all; Adzuna has a real free tier (25/min, 250/day); JSearch free plan is 200 requests/month. Live mode proven by the worker (one Gemini match call: score 75, evidence verbatim). Deviations recorded: httpx client pattern mirrored from llm.py (VM proxy), search sources dict adds an "Adzuna" key, must-have section parsing bug found and fixed in verification.

## S3 — Tailored CV + cover letter
Status: DONE (2026-12-02, verified by coordinator)
- Tailored CV endpoint (same facts, never invent experience)
- Cover letter endpoint
- Pipeline visibility (frontend): the tailored-CV and cover-letter steps show their inputs and outputs inspectably
- BUILD-NOTES.md updated to record Sprint 3 as built
- Verified by coordinator: tailored CV kept every employer/date/skill from the original and contained none of the planted fakes (Acme Corp, Globex, Initech, Oracle, Salesforce, Power Apps, Power Automate); cover letter names company + role; user B 403 on A's ids. One real bug caught in verification and fixed by the coordinator: the mock cover letter echoed the raw job description into its opening paragraph (including nice-to-have skills the candidate does not have). Fixed in app/agents/cover.py — the opening now cites only matching skills the resume genuinely shows; re-verified with zero fakes present. Live mode proven by the worker (one genuine LLM-rewritten CV passing all no-invention checks, after a false-positive fix in facts.py for education date ranges).

## S4 — Tracker + polish + tests + Docker + deploy prep
Status: DONE (2026-12-02, verified by coordinator)
- Tracker CRUD API + frontend tracker view
- Frontend polish: all flows end to end, full visible pipeline (every step inspectable), mode banner everywhere
- Seed demo data: "Load demo data" for the signed-in user only (demo resume based on a real data-analyst profile with contact details removed; 2–3 real public job postings; all labelled "Demo data"; no lorem ipsum)
- pytest suite (matching, auth isolation, mock-mode e2e) — all green
- Dockerfile + render.yaml + README (local run, Render deploy steps, Gemini key setup)
- BUILD-NOTES.md updated to record Sprint 4 as built (final)
- Verified by coordinator: 17/17 pytest pass; full mock-mode e2e flow live (match 100, tailor 200, letter 200, tracker create/filter/patch, demo seed 1 resume + 3 jobs all demo:true, demo clear removed exactly the demo rows, own data untouched); demo resume is realistic with no contact details; NEORSD demo job carries the real $72,700–$90,875 range; branding grep clean (only the disclosed vault-path exception and the US23 rule text). Docker build could NOT be run here (no Docker on the VM) — Dockerfile validated by review only; README states the free-tier no-persistent-disk limit honestly. One extraction nit noted, not blocking: the demo NEORSD job's "Nice to have" header line is stored as a requirement line.

## S5 — Auth polish + onboarding + multi-agent discovery dashboard
Status: DONE (2026-12-03, verified by coordinator)
- Full-name sign-up (min 8 characters, confirm password, show/hide password, client + server validation); forgot-password link + secure token-based recovery (hashed token, 1-hour expiry, single-use, sessions revoked; dev/demo only without an email service — no email service invented, token only returned when `APP_RESET_TOKEN_IN_RESPONSE=1`)
- Onboarding (persisted per user, editable later): resume upload PDF/DOCX (5 MB cap; parser now also extracts certifications and projects), multiple locations + Remote/Hybrid/On-site, employment types Full-time/Internship/Contract, preferred roles with per-type suggestions (free text allowed)
- Multi-agent discovery (`app/agents/discovery.py`): Orchestrator fans out in parallel to LinkedIn, Indeed, Glassdoor, ZipRecruiter (JSearch), Dice (always unavailable — no public API), and Company Career Portal (Adzuna + known ATS hosts only, nothing fabricated) agents, then Resume Matching and Verification/QC (dedupe, link validation, role alignment); per-source statuses with reasons; never generates fake listings
- Weighted explainable matching: skills 40%, experience 25%, responsibilities 20%, education + certifications 10%, preferred 5%, with per-component breakdown, matching/missing skills, categories (Excellent/Strong/Good/Moderate/Low), and a written explanation; labelled as estimated compatibility. Scoring is rule-based in both modes (the LLM is not used for the number)
- Dashboard: role tabs, job cards with match badge + breakdown, filters (role, location, employment type, arrangement, minimum match, source, posting date), sorting (highest match, most recently posted), Refresh Jobs button, loading/empty/unavailable-source states, verified Apply Now links
- Profile management (name/email update, resume replace, delete resume, delete account with confirmation), navigation sidebar, responsive layout, color-coded match percentages; existing pipeline views (match/ATS/tailor/cover/tracker) kept working
- Behaviour change (deliberate): with no provider key, `/api/jobs/search` now returns empty results with all sources "unavailable" instead of sample listings; demo seed data is never mixed into search results
- BUILD-NOTES.md, README.md, ARCHITECTURE.md, BACKLOG.md updated to record Sprint 5
- Verified by coordinator: 35/35 pytest pass (16 new Sprint 5 tests: auth validation + recovery token flow, onboarding persistence + suggestions, DOCX parse, discovery empty-with-statuses, verification dedupe/link/role checks, filter/sort, profile update + account deletion, isolation); local uvicorn smoke test — sign up → onboarding → resume upload (certifications/projects parsed) → discover (empty results, all sources unavailable with reasons) → forgot/reset (single-use enforced, new password logs in) → profile → demo seed + match (score 85, Strong Match, full breakdown); frontend files served (/, /static/app.js, /static/sprint5.js all 200). Docker build could NOT be run here (no Docker on the VM) — Dockerfile validated by review only; the Render redeploy is verified after push.

## Sprint log
- 2026-12-02 S0 done by coordinator.
- 2026-12-02 S1 done and verified by coordinator: backend (auth, resume upload/parse, LLM live+mock) + frontend shell; isolation proven (user B empty list, 403 on user A's resume); live Gemini call proven via vault.
- 2026-12-02 Folded in sunshine's additional instruction: BUILD-NOTES.md (living doc, updated every sprint) created at v1; visible-pipeline requirement and seed demo data added to BACKLOG (US20/US21/US22), SPRINTS, and ARCHITECTURE.md.
- 2026-12-02 Hard rule added (US23): no Muse branding anywhere; build it like a human built it, like her — Sindhuja Lakkapally (sindhulkp) as author/owner. Written into ARCHITECTURE.md, BACKLOG, SPRINTS, README, BUILD-NOTES.md, and the app footer.
- 2026-12-02 Realism requirement added (US24): the finished product must feel like a real working product — realistic UI, realistic data drawn from her real job-search world (data analyst / BI roles, real companies she applies to), realistic behaviour with no dead ends or fake spinners, and honest labelling for anything not fully real yet. Written into ARCHITECTURE.md, BACKLOG, and SPRINTS.
- 2026-12-02 Multi-source job ingestion added (US25–US29, S2 scope): search LinkedIn, Indeed, Glassdoor, Dice, ZipRecruiter via legitimate APIs/feeds only (Adzuna / JSearch-style), no scraping of login-walled pages, job-link paste stays as the fallback, sample listings labelled. Written into BACKLOG (E13), ARCHITECTURE.md, SPRINTS (S2), and BUILD-NOTES.md.
- 2026-12-02 S2 done and verified by coordinator; S3 done and verified by coordinator (incl. a cover-letter echo bug caught and fixed in verification); S4 done and verified by coordinator (17/17 pytest green, full mock e2e flow live). Pushed to GitHub: https://github.com/sindhulkp/job-application-helper, commit 25782eca81e154f30e2441554426afd4fc2b4d29 (34 files). Render deploy is sunshine's click — steps in README.md.
- 2026-12-03 S5 done and verified by coordinator (35/35 pytest green, local uvicorn smoke test passed end to end). Pushed to GitHub (see deploy log in BUILD-NOTES.md); Render auto-deploys on push to main.
