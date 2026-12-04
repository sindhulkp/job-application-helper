"""SQLite storage for the Job Application Helper.

Standard-library sqlite3 only, no ORM. The DB file lives at
<project>/data/app.db and is created on first run. Every query on a
user-owned table MUST filter by the session user's id — the helpers
below take ``user_id`` explicitly so callers cannot forget it.
"""

import os
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("APP_DB_PATH", PROJECT_ROOT / "data" / "app.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
-- Password-reset tokens: only the SHA-256 hash is stored, never the
-- raw token. One hour expiry, single use (used_at set on consume).
CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);
-- Onboarding preferences, one row per user. JSON lists so the user
-- never has to re-enter the same information on sign-in.
CREATE TABLE IF NOT EXISTS onboarding (
    user_id INTEGER PRIMARY KEY,
    locations_json TEXT NOT NULL DEFAULT '[]',
    work_arrangements_json TEXT NOT NULL DEFAULT '[]',
    employment_types_json TEXT NOT NULL DEFAULT '[]',
    roles_json TEXT NOT NULL DEFAULT '[]',
    completed INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS resumes (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    parsed_json TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    title TEXT,
    company TEXT,
    url TEXT,
    description TEXT NOT NULL,
    extracted_json TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    resume_id INTEGER,
    job_id INTEGER,
    kind TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    job_id INTEGER,
    resume_id INTEGER,
    status TEXT NOT NULL,
    deadline TEXT,
    notes TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

# Sprint 4: demo rows are marked so the UI can label them "Demo data"
# and "Remove demo data" can clear exactly those rows. Older databases
# created before this column existed get it added on first connect.
_DEMO_COLUMNS = (
    ("resumes", "is_demo"),
    ("jobs", "is_demo"),
    ("applications", "is_demo"),
)


def _ensure_demo_columns(conn: sqlite3.Connection) -> None:
    for table, column in _DEMO_COLUMNS:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
        if column not in cols:
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0"
            )
    # Sprint 5: full_name added to users after launch.
    cols = [r[1] for r in conn.execute("PRAGMA table_info(users)")]
    if "full_name" not in cols:
        conn.execute(
            "ALTER TABLE users ADD COLUMN full_name TEXT NOT NULL DEFAULT ''"
        )


def get_connection() -> sqlite3.Connection:
    """Open a connection (creating the DB file and schema if needed)."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    _ensure_demo_columns(conn)
    conn.commit()
    return conn


def init_db() -> None:
    """Create the schema if it does not exist yet."""
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


# --- users -----------------------------------------------------------------

def create_user(email: str, password_hash: str, created_at: str,
                full_name: str = "") -> dict:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, full_name, created_at)"
            " VALUES (?, ?, ?, ?)",
            (email, password_hash, full_name, created_at),
        )
        conn.commit()
        return get_user_by_id(cur.lastrowid)


def update_user(user_id: int, fields: dict) -> dict | None:
    """Update full_name and/or email (email must stay unique)."""
    allowed = {"full_name", "email"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return get_user_by_id(user_id)
    clause = ", ".join(f"{k} = ?" for k in sets)
    with get_connection() as conn:
        conn.execute(
            f"UPDATE users SET {clause} WHERE id = ?",
            (*sets.values(), user_id),
        )
        conn.commit()
        return get_user_by_id(user_id)


def set_user_password(user_id: int, password_hash: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (password_hash, user_id),
        )
        conn.commit()


def delete_user(user_id: int) -> None:
    """Delete a user and every row they own (sessions, resets,
    onboarding, resumes, jobs, analyses, applications)."""
    with get_connection() as conn:
        for table in ("sessions", "password_resets", "onboarding",
                      "resumes", "jobs", "analyses", "applications"):
            conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()


# --- password resets -------------------------------------------------------

def create_password_reset(user_id: int, token_hash: str, created_at: str,
                          expires_at: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO password_resets (user_id, token_hash, created_at,"
            " expires_at) VALUES (?, ?, ?, ?)",
            (user_id, token_hash, created_at, expires_at),
        )
        conn.commit()


def get_password_reset_by_token_hash(token_hash: str):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM password_resets WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        return dict(row) if row else None


def mark_password_reset_used(reset_id: int, used_at: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE password_resets SET used_at = ? WHERE id = ?",
            (used_at, reset_id),
        )
        conn.commit()


def delete_password_resets_for_user(user_id: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM password_resets WHERE user_id = ?", (user_id,)
        )
        conn.commit()


def delete_user_sessions(user_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        conn.commit()


# --- onboarding ------------------------------------------------------------

def get_onboarding(user_id: int):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM onboarding WHERE user_id = ?", (user_id,)
        ).fetchone()
        return dict(row) if row else None


def upsert_onboarding(user_id: int, locations: list, work_arrangements: list,
                      employment_types: list, roles: list, completed: bool,
                      updated_at: str) -> dict:
    import json as _json
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO onboarding (user_id, locations_json,"
            " work_arrangements_json, employment_types_json, roles_json,"
            " completed, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET"
            " locations_json = excluded.locations_json,"
            " work_arrangements_json = excluded.work_arrangements_json,"
            " employment_types_json = excluded.employment_types_json,"
            " roles_json = excluded.roles_json,"
            " completed = excluded.completed,"
            " updated_at = excluded.updated_at",
            (user_id, _json.dumps(locations), _json.dumps(work_arrangements),
             _json.dumps(employment_types), _json.dumps(roles),
             1 if completed else 0, updated_at),
        )
        conn.commit()
        return get_onboarding(user_id)


def get_user_by_email(email: str):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: int):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return dict(row) if row else None


# --- sessions ---------------------------------------------------------------

def create_session(user_id: int, token_hash: str, created_at: str, expires_at: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO sessions (user_id, token_hash, created_at, expires_at)"
            " VALUES (?, ?, ?, ?)",
            (user_id, token_hash, created_at, expires_at),
        )
        conn.commit()


def get_session_by_token_hash(token_hash: str):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE token_hash = ?", (token_hash,)
        ).fetchone()
        return dict(row) if row else None


def delete_session(token_hash: str) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        conn.commit()


def delete_expired_sessions(now_iso: str) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now_iso,))
        conn.commit()


# --- resumes ----------------------------------------------------------------

def create_resume(user_id: int, filename: str, raw_text: str, parsed_json: str,
                  created_at: str, is_demo: bool = False) -> dict:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO resumes (user_id, filename, raw_text, parsed_json,"
            " is_demo, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, filename, raw_text, parsed_json, 1 if is_demo else 0,
             created_at),
        )
        conn.commit()
        return get_resume(cur.lastrowid, user_id)


def list_resumes(user_id: int) -> list:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM resumes WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_resume(resume_id: int, user_id: int):
    """Return the resume only if it belongs to user_id, else None."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM resumes WHERE id = ? AND user_id = ?",
            (resume_id, user_id),
        ).fetchone()
        return dict(row) if row else None


def resume_exists_for_other_user(resume_id: int, user_id: int) -> bool:
    """True if the resume exists but belongs to someone else (for 403 vs 404)."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM resumes WHERE id = ? AND user_id != ?",
            (resume_id, user_id),
        ).fetchone()
        return row is not None


def delete_resume(resume_id: int, user_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM resumes WHERE id = ? AND user_id = ?",
            (resume_id, user_id),
        )
        conn.commit()
        return cur.rowcount > 0


# --- jobs -------------------------------------------------------------------

def create_job(user_id: int, title, company, url, description: str,
               extracted_json: str, created_at: str, is_demo: bool = False) -> dict:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO jobs (user_id, title, company, url, description,"
            " extracted_json, is_demo, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, title, company, url, description, extracted_json,
             1 if is_demo else 0, created_at),
        )
        conn.commit()
        return get_job(cur.lastrowid, user_id)


def list_jobs(user_id: int) -> list:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_job(job_id: int, user_id: int):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE id = ? AND user_id = ?",
            (job_id, user_id),
        ).fetchone()
        return dict(row) if row else None


def job_exists_for_other_user(job_id: int, user_id: int) -> bool:
    """True if the job exists but belongs to someone else (for 403 vs 404)."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM jobs WHERE id = ? AND user_id != ?",
            (job_id, user_id),
        ).fetchone()
        return row is not None


def delete_job(job_id: int, user_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM jobs WHERE id = ? AND user_id = ?", (job_id, user_id)
        )
        conn.commit()
        return cur.rowcount > 0


# --- analyses ---------------------------------------------------------------

def create_analysis(user_id: int, resume_id, job_id, kind: str,
                    result_json: str, created_at: str) -> dict:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO analyses (user_id, resume_id, job_id, kind, result_json,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, resume_id, job_id, kind, result_json, created_at),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM analyses WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def list_analyses(user_id: int, kind: str | None = None) -> list:
    with get_connection() as conn:
        if kind:
            rows = conn.execute(
                "SELECT * FROM analyses WHERE user_id = ? AND kind = ?"
                " ORDER BY id DESC",
                (user_id, kind),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM analyses WHERE user_id = ? ORDER BY id DESC",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]


# --- applications -----------------------------------------------------------

def create_application(user_id: int, job_id, resume_id, status: str,
                       deadline, notes, created_at: str, is_demo: bool = False) -> dict:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO applications (user_id, job_id, resume_id, status,"
            " deadline, notes, is_demo, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, job_id, resume_id, status, deadline, notes,
             1 if is_demo else 0, created_at, created_at),
        )
        conn.commit()
        return get_application(cur.lastrowid, user_id)


def list_applications(user_id: int, status: str | None = None) -> list:
    with get_connection() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM applications WHERE user_id = ? AND status = ?"
                " ORDER BY id DESC",
                (user_id, status),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM applications WHERE user_id = ? ORDER BY id DESC",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def get_application(application_id: int, user_id: int):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM applications WHERE id = ? AND user_id = ?",
            (application_id, user_id),
        ).fetchone()
        return dict(row) if row else None


def update_application(application_id: int, user_id: int, fields: dict,
                       updated_at: str):
    allowed = {"job_id", "resume_id", "status", "deadline", "notes", "is_demo"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return get_application(application_id, user_id)
    clause = ", ".join(f"{k} = ?" for k in sets) + ", updated_at = ?"
    with get_connection() as conn:
        conn.execute(
            f"UPDATE applications SET {clause} WHERE id = ? AND user_id = ?",
            (*sets.values(), updated_at, application_id, user_id),
        )
        conn.commit()
        return get_application(application_id, user_id)


def delete_application(application_id: int, user_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM applications WHERE id = ? AND user_id = ?",
            (application_id, user_id),
        )
        conn.commit()
        return cur.rowcount > 0


def application_exists_for_other_user(application_id: int, user_id: int) -> bool:
    """True if the application exists but belongs to someone else."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM applications WHERE id = ? AND user_id != ?",
            (application_id, user_id),
        ).fetchone()
        return row is not None


# --- demo data --------------------------------------------------------------

def has_demo_rows(user_id: int) -> bool:
    """True if this user already has any demo-marked rows."""
    with get_connection() as conn:
        for table in ("resumes", "jobs", "applications"):
            row = conn.execute(
                f"SELECT id FROM {table} WHERE user_id = ? AND is_demo = 1 LIMIT 1",
                (user_id,),
            ).fetchone()
            if row is not None:
                return True
        return False


def delete_demo_rows(user_id: int) -> dict:
    """Remove every demo-marked row belonging to this user, plus any
    application linked to a demo job or demo resume. Returns counts."""
    with get_connection() as conn:
        demo_job_ids = [
            r[0] for r in conn.execute(
                "SELECT id FROM jobs WHERE user_id = ? AND is_demo = 1",
                (user_id,),
            )
        ]
        demo_resume_ids = [
            r[0] for r in conn.execute(
                "SELECT id FROM resumes WHERE user_id = ? AND is_demo = 1",
                (user_id,),
            )
        ]
        counts = {}
        # Applications first: those marked demo, or linked to demo rows.
        if demo_job_ids or demo_resume_ids:
            cur = conn.execute(
                "DELETE FROM applications WHERE user_id = ? AND (is_demo = 1"
                " OR job_id IN (%s) OR resume_id IN (%s))"
                % (
                    ",".join("?" * len(demo_job_ids)) if demo_job_ids else "NULL",
                    ",".join("?" * len(demo_resume_ids)) if demo_resume_ids else "NULL",
                ),
                (user_id, *demo_job_ids, *demo_resume_ids),
            )
        else:
            cur = conn.execute(
                "DELETE FROM applications WHERE user_id = ? AND is_demo = 1",
                (user_id,),
            )
        counts["applications"] = cur.rowcount
        cur = conn.execute(
            "DELETE FROM jobs WHERE user_id = ? AND is_demo = 1", (user_id,)
        )
        counts["jobs"] = cur.rowcount
        cur = conn.execute(
            "DELETE FROM resumes WHERE user_id = ? AND is_demo = 1", (user_id,)
        )
        counts["resumes"] = cur.rowcount
        conn.commit()
        return counts
