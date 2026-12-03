"""FastAPI app: wiring for auth, resumes, jobs, match, ATS, static
frontend, /health.

Sprint 1 scope: auth routes + resume routes. Sprint 2 adds jobs,
job search, match and ATS routes. Sprint 3 adds the tailored CV and
cover letter routes. The tracker routes land in Sprint 4 against the
same contract in ARCHITECTURE.md.
"""

import io
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pypdf import PdfReader

from . import auth, db
from .agents import ats as ats_agent
from .agents import cover as cover_agent
from .agents import demo as demo_agent
from .agents import jobs as jobs_agent
from .agents import jobsearch as jobsearch_agent
from .agents import matcher as matcher_agent
from .agents import resume as resume_agent
from .agents import tailor as tailor_agent
from .llm import MODE

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_EXTENSIONS = {".pdf", ".txt"}

app = FastAPI(title="Job Application Helper")
STATIC_DIR = Path(__file__).resolve().parent / "static"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- request models ----------------------------------------------------------

class AuthBody(BaseModel):
    email: str
    password: str


class JobBody(BaseModel):
    title: str | None = None
    company: str | None = None
    description: str | None = None
    url: str | None = None


class PairBody(BaseModel):
    resume_id: int
    job_id: int


class CoverBody(BaseModel):
    resume_id: int
    job_id: int
    tone: str | None = None


VALID_STATUSES = ("applied", "interviewing", "offer", "rejected")


class ApplicationBody(BaseModel):
    job_id: int | None = None
    resume_id: int | None = None
    status: str
    deadline: str | None = None
    notes: str | None = None


class ApplicationPatchBody(BaseModel):
    job_id: int | None = None
    resume_id: int | None = None
    status: str | None = None
    deadline: str | None = None
    notes: str | None = None


# --- helpers -----------------------------------------------------------------

def _validate_auth_body(body: AuthBody) -> tuple[str, str]:
    email = (body.email or "").strip().lower()
    password = body.password or ""
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="A valid email is required")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    return email, password


def _resume_out(row: dict) -> dict:
    return {
        "id": row["id"],
        "filename": row["filename"],
        "created_at": row["created_at"],
        "demo": bool(row.get("is_demo")),
        "parsed": json.loads(row["parsed_json"]),
    }


def _job_out(row: dict) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "company": row["company"],
        "url": row["url"],
        "description": row["description"],
        "demo": bool(row.get("is_demo")),
        "extracted": json.loads(row["extracted_json"]),
        "created_at": row["created_at"],
    }


def _application_out(row: dict, user_id: int) -> dict:
    """Application plus the linked job's title for the tracker list."""
    job_title = None
    if row.get("job_id"):
        job = db.get_job(row["job_id"], user_id)
        if job is not None:
            job_title = job["title"]
    return {
        "id": row["id"],
        "job_id": row["job_id"],
        "resume_id": row["resume_id"],
        "job_title": job_title,
        "status": row["status"],
        "deadline": row["deadline"],
        "notes": row["notes"],
        "demo": bool(row.get("is_demo")),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _sanitise_filename(name: str) -> str:
    name = os.path.basename(name or "resume")
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return name or "resume"


async def _extract_text(upload: UploadFile) -> tuple[str, str]:
    """Read an uploaded file, enforce size/type limits, return (filename, text)."""
    filename = _sanitise_filename(upload.filename or "resume")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF or plain-text (.txt) resumes are accepted",
        )
    data = await upload.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 5 MB")
    if ext == ".txt":
        return filename, data.decode("utf-8", errors="replace")
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the PDF file")
    text = "\n".join(pages).strip()
    if not text:
        raise HTTPException(
            status_code=400, detail="No text could be extracted from the PDF"
        )
    return filename, text


# --- app lifecycle -----------------------------------------------------------

@app.on_event("startup")
def _startup() -> None:
    db.init_db()


# --- health ------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    return {"ok": True, "llm": MODE}


# --- auth --------------------------------------------------------------------

@app.post("/api/auth/signup", status_code=201)
def signup(body: AuthBody, response: Response) -> dict:
    email, password = _validate_auth_body(body)
    if db.get_user_by_email(email) is not None:
        raise HTTPException(status_code=400, detail="Email already registered")
    user = db.create_user(email, auth.hash_password(password), _now_iso())
    token = auth.create_session_for_user(user["id"])
    auth.set_session_cookie(response, token)
    return auth.public_user(user)


@app.post("/api/auth/login")
def login(body: AuthBody, response: Response) -> dict:
    email, password = _validate_auth_body(body)
    user = db.get_user_by_email(email)
    if user is None or not auth.check_password(password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = auth.create_session_for_user(user["id"])
    auth.set_session_cookie(response, token)
    return auth.public_user(user)


@app.post("/api/auth/logout")
def logout(response: Response, session: str | None = Cookie(default=None),
           user: dict = Depends(auth.get_current_user)) -> dict:
    auth.destroy_session(session)
    auth.clear_session_cookie(response)
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: dict = Depends(auth.get_current_user)) -> dict:
    return user


# --- resumes -----------------------------------------------------------------

@app.post("/api/resumes", status_code=201)
async def create_resume(
    file: UploadFile | None = File(default=None),
    text: str | None = Form(default=None),
    user: dict = Depends(auth.get_current_user),
) -> dict:
    if file is not None:
        filename, raw_text = await _extract_text(file)
    elif text and text.strip():
        filename = "pasted.txt"
        raw_text = text
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide a resume file (PDF/.txt, max 5 MB) or pasted text",
        )
    parsed = resume_agent.parse_resume(raw_text)
    row = db.create_resume(
        user["id"], filename, raw_text, json.dumps(parsed), _now_iso()
    )
    return _resume_out(row)


@app.get("/api/resumes")
def list_resumes(user: dict = Depends(auth.get_current_user)) -> list:
    return [_resume_out(r) for r in db.list_resumes(user["id"])]


@app.get("/api/resumes/{resume_id}")
def get_resume(resume_id: int, user: dict = Depends(auth.get_current_user)) -> dict:
    row = db.get_resume(resume_id, user["id"])
    if row is None:
        if db.resume_exists_for_other_user(resume_id, user["id"]):
            raise HTTPException(status_code=403, detail="Not your resume")
        raise HTTPException(status_code=404, detail="Resume not found")
    return _resume_out(row)


@app.delete("/api/resumes/{resume_id}")
def delete_resume(resume_id: int, user: dict = Depends(auth.get_current_user)) -> dict:
    if not db.delete_resume(resume_id, user["id"]):
        if db.resume_exists_for_other_user(resume_id, user["id"]):
            raise HTTPException(status_code=403, detail="Not your resume")
        raise HTTPException(status_code=404, detail="Resume not found")
    return {"ok": True}


# --- jobs --------------------------------------------------------------------

@app.post("/api/jobs", status_code=201)
def create_job(body: JobBody, user: dict = Depends(auth.get_current_user)) -> dict:
    description = (body.description or "").strip()
    url = (body.url or "").strip() or None
    if not description and not url:
        raise HTTPException(
            status_code=400,
            detail="Paste a job description or a job link",
        )
    if not description:
        # Link only: fetch the posting page. A fetch failure is a
        # clear 400, never a crash — the user pastes the text instead.
        try:
            description = jobs_agent.fetch_job_text(url)
        except jobs_agent.JobFetchError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    extracted = jobs_agent.extract_job(description, url=url)
    row = db.create_job(
        user["id"],
        (body.title or "").strip() or None,
        (body.company or "").strip() or None,
        url,
        description,
        json.dumps(extracted),
        _now_iso(),
    )
    return _job_out(row)


@app.get("/api/jobs/search")
def search_jobs_endpoint(
    q: str = "",
    location: str = "",
    source: str = "",
    user: dict = Depends(auth.get_current_user),
) -> dict:
    filters = {"source": source} if source.strip() else None
    results, sources = jobsearch_agent.search_jobs(q, location, filters)
    return {"results": results, "sources": sources}


@app.get("/api/jobs")
def list_jobs(user: dict = Depends(auth.get_current_user)) -> list:
    return [_job_out(r) for r in db.list_jobs(user["id"])]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: int, user: dict = Depends(auth.get_current_user)) -> dict:
    row = db.get_job(job_id, user["id"])
    if row is None:
        if db.job_exists_for_other_user(job_id, user["id"]):
            raise HTTPException(status_code=403, detail="Not your job")
        raise HTTPException(status_code=404, detail="Job not found")
    return _job_out(row)


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: int, user: dict = Depends(auth.get_current_user)) -> dict:
    if not db.delete_job(job_id, user["id"]):
        if db.job_exists_for_other_user(job_id, user["id"]):
            raise HTTPException(status_code=403, detail="Not your job")
        raise HTTPException(status_code=404, detail="Job not found")
    return {"ok": True}


# --- match & ATS -------------------------------------------------------------

def _load_pair(resume_id: int, job_id: int, user: dict) -> tuple[dict, dict]:
    """Load a resume + job owned by this user, or raise 403/404."""
    resume = db.get_resume(resume_id, user["id"])
    if resume is None:
        if db.resume_exists_for_other_user(resume_id, user["id"]):
            raise HTTPException(status_code=403, detail="Not your resume")
        raise HTTPException(status_code=404, detail="Resume not found")
    job = db.get_job(job_id, user["id"])
    if job is None:
        if db.job_exists_for_other_user(job_id, user["id"]):
            raise HTTPException(status_code=403, detail="Not your job")
        raise HTTPException(status_code=404, detail="Job not found")
    return resume, job


@app.post("/api/match")
def run_match(body: PairBody, user: dict = Depends(auth.get_current_user)) -> dict:
    resume, job = _load_pair(body.resume_id, body.job_id, user)
    result = matcher_agent.match_resume_job(
        resume["raw_text"],
        json.loads(resume["parsed_json"]),
        json.loads(job["extracted_json"]),
    )
    db.create_analysis(
        user["id"], body.resume_id, body.job_id, "match",
        json.dumps(result), _now_iso(),
    )
    return result


@app.post("/api/ats")
def run_ats(body: PairBody, user: dict = Depends(auth.get_current_user)) -> dict:
    resume, job = _load_pair(body.resume_id, body.job_id, user)
    result = ats_agent.ats_tips(
        resume["raw_text"],
        json.loads(resume["parsed_json"]),
        json.loads(job["extracted_json"]),
    )
    db.create_analysis(
        user["id"], body.resume_id, body.job_id, "ats",
        json.dumps(result), _now_iso(),
    )
    return result


# --- tailored CV & cover letter ----------------------------------------------

@app.post("/api/tailor")
def run_tailor(body: PairBody, user: dict = Depends(auth.get_current_user)) -> dict:
    resume, job = _load_pair(body.resume_id, body.job_id, user)
    result = tailor_agent.tailor_cv(
        resume["raw_text"],
        json.loads(resume["parsed_json"]),
        json.loads(job["extracted_json"]),
        job_company=job["company"],
    )
    db.create_analysis(
        user["id"], body.resume_id, body.job_id, "tailored_cv",
        json.dumps(result), _now_iso(),
    )
    return result


@app.post("/api/cover-letter")
def run_cover_letter(body: CoverBody, user: dict = Depends(auth.get_current_user)) -> dict:
    resume, job = _load_pair(body.resume_id, body.job_id, user)
    result = cover_agent.write_cover_letter(
        resume["raw_text"],
        json.loads(resume["parsed_json"]),
        json.loads(job["extracted_json"]),
        job_title=job["title"],
        company=job["company"],
        tone=body.tone or "professional",
    )
    db.create_analysis(
        user["id"], body.resume_id, body.job_id, "cover_letter",
        json.dumps(result), _now_iso(),
    )
    return result


# --- apply tracker -----------------------------------------------------------

def _validate_application_refs(job_id, resume_id, user: dict) -> bool:
    """Check a referenced job/resume belongs to this user.

    Returns True if the row is a demo row (so the application inherits
    the demo label). Raises 403 when the id belongs to someone else,
    404 when it does not exist at all.
    """
    is_demo = False
    if job_id is not None:
        job = db.get_job(job_id, user["id"])
        if job is None:
            if db.job_exists_for_other_user(job_id, user["id"]):
                raise HTTPException(status_code=403, detail="Not your job")
            raise HTTPException(status_code=404, detail="Job not found")
        is_demo = is_demo or bool(job.get("is_demo"))
    if resume_id is not None:
        resume = db.get_resume(resume_id, user["id"])
        if resume is None:
            if db.resume_exists_for_other_user(resume_id, user["id"]):
                raise HTTPException(status_code=403, detail="Not your resume")
            raise HTTPException(status_code=404, detail="Resume not found")
        is_demo = is_demo or bool(resume.get("is_demo"))
    return is_demo


def _load_application(application_id: int, user: dict) -> dict:
    row = db.get_application(application_id, user["id"])
    if row is None:
        if db.application_exists_for_other_user(application_id, user["id"]):
            raise HTTPException(status_code=403, detail="Not your application")
        raise HTTPException(status_code=404, detail="Application not found")
    return row


@app.get("/api/applications")
def list_applications(status: str | None = None,
                      user: dict = Depends(auth.get_current_user)) -> list:
    if status is not None and status not in VALID_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="Status must be one of: " + ", ".join(VALID_STATUSES),
        )
    return [_application_out(r, user["id"])
            for r in db.list_applications(user["id"], status)]


@app.post("/api/applications", status_code=201)
def create_application(body: ApplicationBody,
                       user: dict = Depends(auth.get_current_user)) -> dict:
    if body.status not in VALID_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="Status must be one of: " + ", ".join(VALID_STATUSES),
        )
    is_demo = _validate_application_refs(body.job_id, body.resume_id, user)
    row = db.create_application(
        user["id"],
        body.job_id,
        body.resume_id,
        body.status,
        (body.deadline or "").strip() or None,
        (body.notes or "").strip() or None,
        _now_iso(),
        is_demo=is_demo,
    )
    return _application_out(row, user["id"])


@app.patch("/api/applications/{application_id}")
def update_application(application_id: int, body: ApplicationPatchBody,
                       user: dict = Depends(auth.get_current_user)) -> dict:
    row = _load_application(application_id, user)
    if body.status is not None and body.status not in VALID_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="Status must be one of: " + ", ".join(VALID_STATUSES),
        )
    is_demo = _validate_application_refs(
        body.job_id if body.job_id is not None else row["job_id"],
        body.resume_id if body.resume_id is not None else row["resume_id"],
        user,
    )
    fields: dict = {}
    if body.job_id is not None:
        fields["job_id"] = body.job_id
    if body.resume_id is not None:
        fields["resume_id"] = body.resume_id
    if body.status is not None:
        fields["status"] = body.status
    if body.deadline is not None:
        fields["deadline"] = body.deadline.strip() or None
    if body.notes is not None:
        fields["notes"] = body.notes.strip() or None
    # An application linked to demo data stays labelled demo.
    if is_demo:
        fields["is_demo"] = 1
    updated = db.update_application(
        application_id, user["id"], fields, _now_iso()
    )
    return _application_out(updated, user["id"])


@app.delete("/api/applications/{application_id}")
def delete_application(application_id: int,
                       user: dict = Depends(auth.get_current_user)) -> dict:
    _load_application(application_id, user)
    db.delete_application(application_id, user["id"])
    return {"ok": True}


# --- demo data ---------------------------------------------------------------

@app.post("/api/demo/seed", status_code=201)
def seed_demo(user: dict = Depends(auth.get_current_user)) -> dict:
    """Add the demo resume + demo jobs to the signed-in user's account
    only. If demo data is already there, return it without duplicating."""
    if db.has_demo_rows(user["id"]):
        return {
            "seeded": False,
            "resumes": [_resume_out(r) for r in db.list_resumes(user["id"])
                        if r.get("is_demo")],
            "jobs": [_job_out(r) for r in db.list_jobs(user["id"])
                     if r.get("is_demo")],
            "detail": "Demo data is already loaded for this account.",
        }
    parsed = resume_agent.parse_resume(demo_agent.DEMO_RESUME_TEXT)
    resume = db.create_resume(
        user["id"], demo_agent.DEMO_RESUME_FILENAME, demo_agent.DEMO_RESUME_TEXT,
        json.dumps(parsed), _now_iso(), is_demo=True,
    )
    jobs = []
    for job in demo_agent.DEMO_JOBS:
        extracted = jobs_agent.extract_job(job["description"], url=job["url"])
        jobs.append(db.create_job(
            user["id"], job["title"], job["company"], job["url"],
            job["description"], json.dumps(extracted), _now_iso(),
            is_demo=True,
        ))
    return {
        "seeded": True,
        "resumes": [_resume_out(resume)],
        "jobs": [_job_out(j) for j in jobs],
    }


@app.post("/api/demo/clear")
def clear_demo(user: dict = Depends(auth.get_current_user)) -> dict:
    """Remove every demo row from the signed-in user's account only."""
    return {"removed": db.delete_demo_rows(user["id"])}


# --- static frontend ---------------------------------------------------------
# The frontend worker owns app/static/; mounting must not crash when the
# folder is empty or index.html is missing.

if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def root():
    index = STATIC_DIR / "index.html"
    if index.is_file():
        return FileResponse(index)
    return JSONResponse(
        {"ok": True, "app": "job-application-helper",
         "message": "API is running; frontend not built yet."}
    )
