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
- Their resume, uploaded once and parsed into skills, experience, and education.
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
- Sign-up and login use email and password. Passwords are stored hashed
  (bcrypt), never in plain text. After login the browser holds a session
  cookie; every request checks it, and every database query is filtered
  to the logged-in user.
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

1. **Resume Parser** — In: a resume file (PDF) or pasted text. Out:
   skills, experience, education, and a short summary. Status: done
   in Sprint 1 (verified in mock mode and with one live-AI run).
2. **JD Analyzer** — In: a pasted job description or a job link (the app
   fetches the posting page). Out: requirements, must-haves, keywords,
   and a summary of the role. Status: done in Sprint 2 (verified in
   mock mode and by link fetch).
3. **Matcher** — In: one parsed resume and one analyzed job. Out: a match
   score from 0 to 100, the gaps (what the job asks for that the resume
   does not show), strengths, and evidence (which resume lines support
   which requirement). Status: done in Sprint 2 (verified in mock mode
   and with one live-AI run; every evidence line is quoted word for
   word from the resume).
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

## How to run / demo it

Current status (Sprint 4 done, verified — this is the final sprint):
the backend is built — sign-up, login, resume upload (PDF or pasted
text) with parsing into skills, experience, and education, the LLM
client in live and mock modes, job intake by pasted description or
fetched link, multi-source job search, matching with a score, gaps,
strengths, and evidence quoted from the resume, ATS tips for a
resume–job pair, a tailored CV that rewords and reorders the resume
for one job without inventing anything (with a list of what changed
and why), a cover letter draft for one resume and job in a chosen
tone, and an apply tracker with status, deadlines, and notes. Both
documents are saved with the rest of the analysis history. The
frontend is built — auth views, resume upload and list, job add /
search / list with source labels, a match and ATS view, tailored-CV
and cover-letter views where each step can be opened to inspect what
went in and what came out, a tracker view with a status filter and
edit and delete, and a "Load demo data" button. A pipeline strip at
the top of the app links to each step in order. The app runs end to
end: start the server, sign up, upload a resume, save a job, run a
match, read the ATS tips, generate the tailored CV and the cover
letter, and track the application. User isolation is proven by test:
one user cannot see, change, or delete another user's resumes, jobs,
analyses, or applications, and cannot run the agents on another
user's ids. The test suite (17 tests: matching logic, auth
isolation, mock-mode end-to-end flow, and a cover-letter regression
test) passes. Docker and Render files are in place; the Render
deploy itself is sunshine's click, following the steps in the README.

The demo now is: start the server, open the app, sign up, and either
load the demo data (one demo resume and three demo jobs, all labelled
"Demo data") or upload your own resume and add a job by pasting a
description or a link (or search the boards and save a result). Run a
match, see the score, gaps, and evidence, then generate the tailored
CV (with its list of changes) and the cover letter for the same pair,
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
honestly. With no provider key set, search returns clearly-labelled
sample listings, so the flow still feels real. Third, the demo seed
(Sprint 4) loads realistic sample listings that look like they came
from those boards, labelled as sample data.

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
