"""Authentication: bcrypt passwords + session-cookie tokens.

Passwords: bcrypt, cost 12. Never stored or logged in plaintext.
Sessions: on login a random token (``secrets.token_urlsafe(32)``) is
created; only its SHA-256 is stored in the DB. The cookie is
``session=<token>``, httpOnly, SameSite=Lax, 7-day expiry.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Cookie, Depends, HTTPException, Response

from . import db

SESSION_COOKIE = "session"
SESSION_DAYS = 7
BCRYPT_COST = 12


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_COST)
    ).decode("utf-8")


def check_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session_for_user(user_id: int) -> str:
    """Create a session row and return the raw token for the cookie."""
    token = secrets.token_urlsafe(32)
    now = _now()
    db.create_session(
        user_id,
        _token_hash(token),
        _iso(now),
        _iso(now + timedelta(days=SESSION_DAYS)),
    )
    return token


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE)


def destroy_session(token: str | None) -> None:
    if token:
        db.delete_session(_token_hash(token))


def get_current_user(session: str | None = Cookie(default=None)) -> dict:
    """FastAPI dependency: resolve the session cookie to a user, or 401."""
    if not session:
        raise HTTPException(status_code=401, detail="Not signed in")
    row = db.get_session_by_token_hash(_token_hash(session))
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid session")
    if row["expires_at"] <= _iso(_now()):
        db.delete_session(row["token_hash"])
        raise HTTPException(status_code=401, detail="Session expired")
    user = db.get_user_by_id(row["user_id"])
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid session")
    return public_user(user)


def public_user(user: dict) -> dict:
    return {
        "id": user["id"],
        "email": user["email"],
        "full_name": user.get("full_name") or "",
    }


# --- password recovery ------------------------------------------------------
# Token-based reset, modelled on the session tokens above: the raw
# token is returned once to the caller and only its SHA-256 is stored.
# Tokens expire after 1 hour and are single-use. There is NO email
# service in this app: without SMTP configuration the reset link
# cannot be emailed, so the flow is dev/demo only — see README.md.
# Tokens are never logged and never stored in plain text.

RESET_TOKEN_HOURS = 1


def create_password_reset_token(user_id: int) -> str:
    """Create a reset row and return the raw token (once, to the caller)."""
    token = secrets.token_urlsafe(32)
    now = _now()
    db.create_password_reset(
        user_id,
        _token_hash(token),
        _iso(now),
        _iso(now + timedelta(hours=RESET_TOKEN_HOURS)),
    )
    return token


def consume_password_reset_token(token: str) -> dict | None:
    """Validate a reset token and mark it used. Returns the reset row
    (with user_id) on success, None when missing, expired, or used."""
    if not token:
        return None
    row = db.get_password_reset_by_token_hash(_token_hash(token))
    if row is None:
        return None
    if row.get("used_at"):
        return None
    if row["expires_at"] <= _iso(_now()):
        return None
    db.mark_password_reset_used(row["id"], _iso(_now()))
    return row
