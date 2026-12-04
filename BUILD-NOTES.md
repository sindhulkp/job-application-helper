# Job Application Helper — Build Notes

Author: Sindhuja Lakkapally (sindhulkp).

A living document, updated every sprint. Plain words, no code. Everything
here describes what is actually built — a feature is only listed as done
when it is implemented and verified. Planned work is labelled planned.

## Project use case

Who it is for: job seekers, students, and career switchers who want to
send better applications in less time.

What problem it solves: tailoring an application to each job by hand is
slow and repetitive. You read the job description, compare it with your
resume, guess what the hiring software (ATS) wants, rewrite your CV,
write a cover letter, and then try to remember where you applied and
what happens next. This app does that chain of work for you, with an AI
agent at each step — and it shows you each step, so you can check the
work instead of trusting a black box.

## Final output — what a user ends up with

A signed-in user ends up with:
- Their resume, uploaded once and parsed into skills, experience, education, certifications, and projects. A new upload replaces it — no new account needed.
- Their job preferences, saved once in onboarding (locations, Remote/Hybrid/On-site, employment types, preferred roles) and prefilled every time they sign in.
- A personalized dashboard: jobs found for each preferred role by the multi-agent search, each with a match score, the reasons behind it, and a verified "Apply now" link.
- Jobs they added, by pasting a description or a link.
- For any resume and job pair: a match score with gaps and evidence, ATS
  tips for that exact pair, a tailored CV, and a tailored cover letter.
- An apply tracker: every application with its status (applied,
  interviewing, offer, rejected), deadlines, and notes.
- Everything is theirs alone — no user can see another user's data.

## Architecture (plain words)

- A web app with two parts: a backend that does the work and stores
  data, and a frontend (the pages in the browser) that shows it.
- The backend is Python with FastAPI. Storage is SQLite, a single file
  database. The frontend is plain HTML and JavaScript, no build step.
- Sign-up and login use full name, email, and password (minimum 8
  characters, confirmed twice). Passwords are stored hashed
  (bcrypt), never in plain text. After login the browser holds a session
  cookie; every request checks it, and every database query is filtered
  to the logged-in user. A forgotten password can be reset with a
  secure one-hour, single-use link — but there is no email service in
  the app, so without one the reset link is only available in dev mode
  (see the README); the app does not pretend to send an email it
  cannot send.
- After sign-in, onboarding asks for the resume, preferred locations
  and work arrangement, employment types, and preferred job roles,
  and saves the answers so they are never asked twice.
- The dashboard runs a multi-agent job search for the user's roles:
  an Orchestrator sends the search to one agent per job board at the
  same time, then a matching agent scores each result against the
  resume and a verification agent checks it (no duplicates, the
  application link must work, the title must fit a preferred role)
  before the dashboard shows it.
- The AI is Google Gemini, reached through its OpenAI-compatible
  endpoint. The key comes from an environment variable only, never from
  code or the repo. When no key is set, the app runs in mock mode: the
  agents answer from built-in templates so the demo still works, and
  the screen says so clearly.
- Deployment is Docker plus a Render blueprint file, so the app can run
  on Render's free tier. The tests run in mock mode against a
  throwaway database, with no key and no network calls.

## The agentic flow, step by step

Each step is one agent with one job. What goes in, what comes out.

1. **Resume Parser** — In: a resume file (PDF, DOCX, or pasted text).
   Out: skills, experience, education, certifications, projects, and a
   short summary. Status: done in Sprint 1 (verified in mock mode and
   with one live-AI run); DOCX, certifications, and projects added in
   Sprint 5.
2. **JD Analyzer** — In: a pasted job description or a job link (the app
   fetches the posting page). Out: requirements, must-haves, keywords,
   and a summary of the role. Status: done in Sprint 2 (verified in
   mock mode and by link fetch).
3. **Matcher** — In: one parsed resume and one analyzed job. Out: a match
   score from 0 to 100, the gaps (what the job asks for that the resume
   does not show), strengths, and evidence (which resume lines support
   which requirement). Status: done in Sprint 2, reworked in Sprint 5
   into an explainable weighted score — skills 40%, experience 25%,
   responsibilities 20%, education and certifications 10%, preferred
   qualifications 5% — with a per-part breakdown, matching and missing
   skills, a category (Excellent/Strong/Good/Moderate/Low), and a
   written explanation of how the score was calculated. Scores are
   labelled as estimated compatibility, not guaranteed ATS scores.
   The score is computed from the actual resume and job text in both
   modes, never guessed by the model.
4. **ATS Advisor** — In: the same resume and job. Out: concrete tips for
   getting past applicant tracking software for this exact pair
   (missing keywords, format, length, action verbs). Status: done in
   Sprint 2 (verified in mock mode).
5. **CV Tailor** — In: the resume and the job. Out: a rewritten CV that
   targets this job using only the facts in the original resume. It
   never invents experience, employers, dates, or skills: in live mode
   the model's answer is checked against the resume facts and thrown
   away in favour of a rule-based version if it invents or drops
   anything. Status: done in Sprint 3 (verified in mock mode and with
   live AI; a planted fake employer and fake skills from the job
   posting did not appear in the tailored CV).
6. **Cover Letter Writer** — In: the resume and the job, plus a tone
   (professional, friendly, or concise). Out: a tailored cover letter
   draft for that company and role, 3–4 short paragraphs, grounded
   only in resume facts. Status: done in Sprint 3 (verified in mock
   mode; the letter names the job's company and role).
7. **Apply Tracker** — In: the user's decisions. Out: a tracker of every
   application with status, deadlines, and notes. Status: done in
   Sprint 4 (verified end to end in mock mode: create, filter by
   status, edit, delete; one user cannot touch another user's
   entries).
8. **Discovery Orchestrator** — In: the user's latest resume and saved
   onboarding preferences, plus the role tab they picked. Out: one
   consolidated, scored, verified list of jobs. Status: done in
   Sprint 5. It divides the search by job board and sends it to the
   search agents at the same time, then runs matching and
   verification before returning anything.
9. **Board Search Agents (LinkedIn, Indeed, Glassdoor, ZipRecruiter)**
   — In: a role and a location. Out: that board's real listings,
   through the JSearch aggregator (the only legitimate access — those
   boards have no direct public API). With no JSearch key they report
   "unavailable" with a reason and return nothing. Status: done in
   Sprint 5.
10. **Dice Search Agent** — Always reports "unavailable": Dice has no
    public official API, and the app does not scrape it. Status: done
    in Sprint 5 (honest reporting, not a workaround).
11. **Company Career Portal Agent** — In: a role and a location. Out:
    direct-employer listings: Adzuna results (which link to the
    employer's own posting) plus any result whose application link is
    a known applicant-tracking host (Greenhouse, Lever, Ashby,
    Workday, and similar). It never guesses a board address and never
    invents a listing. Status: done in Sprint 5.
12. **Verification / Quality Control Agent** — In: the raw listings from
    the search agents. Out: the same listings minus duplicates, minus
    listings with a missing or broken application link, minus listings
    whose title does not fit any preferred role — plus a count of what
    was removed and why. Status: done in Sprint 5.

How the flow is shown: the app displays the flow as steps — resume
parsed, job analyzed, match scored with gaps and evidence, tailored CV,
cover letter, tracker — and each step can be opened to inspect what
went in and what came out. Nothing is hidden inside a black box. This
is a product requirement, not decoration: a step that cannot be
inspected is a step that is not done.

## Key concepts used

One-line definitions; the full versions are in the study notes
(agentic-ai-study-notes.md).

- **LLM** — a program that predicts the next words of text; the "brain"
  of every agent here. Used from Sprint 1 (live Gemini or mock mode).
- **Prompt** — the text given to the model: instructions plus the data
  to work on. Used from Sprint 1.
- **System message** — permanent instructions that set an agent's job
  and rules. Used from Sprint 1.
- **Agent** — an LLM plus a job, tools, and memory, working in a loop
  toward a goal. The seven steps above are seven agents. Planned from
  Sprint 2; the resume parser is the first one, being built in Sprint 1.
- **Tool / function calling** — the model asking the code to do something
  real (read a file, fetch a page, write a row). Used from Sprint 2 in
  a simple form: the JD Analyzer fetches a job link and the job search
  calls the board providers; the model itself does not call tools yet.
- **Think → Act → Observe loop (ReAct)** — the agent reasons, acts,
  looks at the result, and repeats until done. Not used yet: the
  agents in this app run in one pass each.
- **Structured output** — answers in a fixed shape so the next step can
  read them reliably. Used from Sprint 1 (resume parsing, match results).
- **RAG (retrieval)** — answering from your own facts instead of
  guessing; here, matching against the actual resume text. Used from
  Sprint 2: the matcher quotes real resume lines as evidence, and the
  live-AI answer is thrown away if any quoted line is not in the resume.
- **Hallucination** — the model inventing a fact that sounds true. The
  CV Tailor guards against it by only using facts from the original
  resume, and the Cover Letter Writer does the same. Used from
  Sprint 3: both agents check the model's answer against the resume
  facts and fall back to a rule-based version if anything is invented
  or dropped.
- **Mock mode vs live mode** — mock: built-in template answers, no key
  needed, clearly labelled. Live: real Gemini answers with a key set.
  Used from Sprint 1.
- **Per-user isolation** — every user only ever sees their own data,
  enforced in every database query and proven by test. Used from Sprint 1.
- **Orchestrator** — one agent that divides a job into independent
  tasks, hands them to specialised worker agents, and consolidates
  their results. Used from Sprint 5 (the discovery search).
- **Verification / quality control** — a final agent that checks the
  other agents' output (duplicates, broken links, off-topic results)
  before the user sees it. Used from Sprint 5.
- **Weighted scoring** — a score built from named parts with fixed
  weights, so anyone can see how the number was calculated. Used
  from Sprint 5 (the matcher: skills 40, experience 25,
  responsibilities 20, education 10, preferred 5).

## How to run / demo it

Current status (Sprint 5 done, verified): everything from Sprint 4,
plus full-name sign-up with password confirmation and show/hide
password, a forgot-password flow (secure token, one hour, single use;
dev/demo only without an email service), onboarding that saves
locations, work arrangement, employment types, and preferred roles,
a multi-agent discovery dashboard with role tabs, filters, sorting,
and a Refresh Jobs button, an explainable weighted match score with
a breakdown, and profile management including account deletion. The
test suite (35 tests: matching logic, auth isolation, mock-mode
end-to-end flow, cover-letter regression, and the Sprint 5 tests for
auth recovery, onboarding, DOCX parsing, discovery, verification,
filters, and account management) passes. Docker and Render files are
in place; the app is live on Render and redeploys automatically on
push to main (see the deploy log below).

The demo now is: start the server, open the app, sign up with your
full name, and complete onboarding — upload a resume (PDF or DOCX),
pick locations and Remote/Hybrid/On-site, pick employment types, and
pick roles from the suggestions (or type your own). The dashboard
then searches for those roles: with no job-board key set it honestly
reports every board as unavailable and shows no listings; with an
Adzuna or JSearch key set it shows real listings with match scores.
Or load the demo data (one demo resume and three demo jobs, all
labelled "Demo data") and run a match on a demo pair to see the
weighted score and its breakdown. Then generate the tailored CV
(with its list of changes) and the cover letter for the same pair,
and add the application to the tracker with a status and a deadline.
The mode banner shows whether answers come from live AI or mock
templates. Full run and deploy instructions are in the README.

## Job sources — where jobs come from

Jobs enter the app three ways. First, the user pastes a job description
or a job link (the app fetches the posting page where it is allowed to).
Second, from Sprint 2, the app searches five job boards — LinkedIn,
Indeed, Glassdoor, Dice, and ZipRecruiter — through legitimate APIs or
feeds only (for example Adzuna's free tier or an aggregator such as
JSearch). No scraping of login-walled pages, no bypassing bot walls or
logins: LinkedIn and Indeed block direct scraping, and the code says so
honestly. Third, the demo seed (Sprint 4) loads a demo resume and three
demo jobs into the user's own account, all labelled "Demo data".

Behaviour change in Sprint 5: with no provider key set, search used to
return clearly-labelled sample listings. It no longer does — it returns
an empty list and reports every board as "unavailable" with a
plain-words reason, because a sample listing presented as a search
result is a fake result, however well it is labelled. The demo seed is
the only sample data left, and it is never mixed into search results.
With a key set, search returns real listings from the boards.

What the Sprint 2 research found, per board: Adzuna has a real free
API (sign up for an app id and key; 25 requests a minute, 250 a day,
2,500 a month) and returns salary ranges and a link to the posting,
but only a short snippet of the description and no per-board source,
so its results are labelled "Adzuna". JSearch (RapidAPI, free plan of
200 requests a month) covers LinkedIn, Indeed, Glassdoor, and
ZipRecruiter in one call and labels each result with its board. Dice
has no public official API at all — only paid third-party scraper
services sell Dice data, which this app does not use — so in live mode
Dice is reported "unavailable" and its fallback is the job-link paste.
LinkedIn and Indeed have no usable open access of their own; they are
only reachable through an aggregator such as JSearch.

## Demo data

Seed demo data (done, Sprint 4): a "Load demo data" button that puts
a demo resume and three demo jobs into the signed-in user's own
account only. The demo resume is modelled on a real data-analyst
profile — roles at Coinbase, Darwinbox, and Innovate Logic, skills
in SQL, Python, Power BI, and DAX, and an FAU master's in Computer
Science — with all contact details removed: no name, no phone, no
email, no address. The demo jobs are the kind she applies to: the
real NEORSD Business Intelligence Developer I posting (Cleveland,
OH, hybrid, $72,700–$90,875), a TK Elevator Business Intelligence
Analyst I posting (Atlanta, GA, hybrid), and a Carnival Analyst,
Business Intelligence posting (Miami, FL, hybrid), the last two
realistic samples modelled on real postings seen on the boards. All
demo data is labelled "Demo data" in the app, and "Remove demo data"
deletes exactly those rows (including tracker entries linked to
them) without touching the user's own data. Seeding twice does not
duplicate anything. No lorem ipsum anywhere.

Realism is a product requirement, not a nice-to-have: the finished app
must feel like a real working product — a clean, believable interface
someone would use daily, realistic data throughout, and behaviour where
every button does what it says and every flow works end to end. No dead
ends, no fake loading spinners that lead nowhere. Anything that cannot
be fully real yet (mock mode, demo data, a step not yet built) is
labelled honestly in the interface instead of faked.

## Deploy log — Dec 3, 2026

- **Live:** https://job-application-helper-zfc8.onrender.com (Render free tier, Blueprint from render.yaml, Docker). Service `job-application-helper`, first deploy from commit 6b7306f completed with no errors; `/health` returns `{"ok":true,"llm":"mock"}`.
- **First-deploy bug, fixed the same day:** the home page loaded but stayed on "Checking service status…" and rendered unstyled — the page asked for `/app.js` and `/styles.css`, which do not exist. The app serves its frontend files under `/static`, so `index.html` now references `/static/app.js` and `/static/styles.css` (commit de3a0ad). Verified locally and live: `/`, `/static/app.js`, `/static/styles.css` all return 200.
- **Still mock mode:** no `LLM_API_KEY` is set on Render, so the live app uses the clearly-labelled mock AI. To switch on live Gemini answers, add the Gemini key as `LLM_API_KEY` in the Render dashboard (Environment) — no redeploy needed, just restart the service. Optional: `ADZUNA_APP_ID`/`ADZUNA_APP_KEY` and `JSEARCH_API_KEY` for live job search; without them the app shows clearly-labelled sample listings.
- **Free-tier limits to remember:** the service sleeps after ~15 minutes idle and takes about a minute to wake; the SQLite database resets on redeploy (no persistent disk).

## Deploy log — Sprint 5, Dec 3, 2026

- **Pushed:** commit ef2796e69b0443c745d7c5db47a406a414d249e2 (38 files) to https://github.com/sindhulkp/job-application-helper — full-name sign-up + password recovery, onboarding, multi-agent discovery dashboard, weighted explainable matching, profile/account management, and the Sprint 5 docs.
- **Live, verified after the redeploy:** https://job-application-helper-zfc8.onrender.com returns 200, `/health` returns `{"ok":true,"llm":"mock"}`, `/static/sprint5.js` returns 200, and the live home page contains the new "Forgot password" link and the dashboard section. Render auto-deployed on push to main; the first check right after the push still served the old build (sprint5.js 404) while the new Docker image was building, and the new build was live a few minutes later.
- **Still mock mode:** no `LLM_API_KEY` is set on Render. Optional: `ADZUNA_APP_ID`/`ADZUNA_APP_KEY` and `JSEARCH_API_KEY` for live job search (now also listed in render.yaml as unset env vars); without them search honestly reports every board as unavailable and shows no listings.
- **Note:** the push included the local `data/app.db` file — it is empty (0 users, 0 resumes, 0 jobs), just the schema, so no user data or secret went into the repo. It predates Sprint 5 and was already in the repo's history the same way.
