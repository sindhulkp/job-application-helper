"""Test setup: throwaway temp database, mock mode (no LLM key), and
small helpers to sign up users and build resume/job fixtures.

No real keys and no network calls anywhere in the tests: the app runs
with LLM_API_KEY unset, so every agent uses its rule-based version.
"""

import os
import sys
import tempfile
import uuid
from pathlib import Path

# Point the app at a throwaway database before importing it.
_TMP = Path(tempfile.mkdtemp(prefix="jah-tests-"))
os.environ["APP_DB_PATH"] = str(_TMP / "test.db")
os.environ.pop("LLM_API_KEY", None)

# Make the project root importable (``import app.main``).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    return TestClient(app)


def signup(client, email=None, full_name="Test User"):
    """Sign up a fresh user; the client keeps the session cookie.
    Email defaults to a unique address: all tests share one temp DB,
    so a fixed address would collide after the first signup."""
    if email is None:
        email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    res = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123",
              "confirm_password": "password123", "full_name": full_name},
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.fixture()
def user_a(client):
    signup(client)
    return client


@pytest.fixture()
def user_b():
    other = TestClient(app)
    signup(other)
    return other


RESUME_TEXT = """Data Analyst
Summary: Data analyst with five years of experience in SQL, Python,
and Power BI, building dashboards and reports.

Skills
SQL, Python, Power BI, DAX, Excel

Experience
Data Analyst — Example Corp, Jan 2021 - Present
- Built Power BI dashboards for weekly sales reporting
- Wrote SQL queries to pull data from the warehouse
- Automated Excel reports with Python

Education
B.S. Computer Science
"""

JOB_TEXT = """Business Intelligence Developer
We are hiring a Business Intelligence Developer to build reports and
dashboards for our teams.

Requirements
- Strong SQL skills and experience with Power BI
- Experience with Oracle databases
- Experience with Salesforce reporting
- Experience with Microsoft Power Apps

Must-haves
- Strong SQL skills and experience with Power BI
- Experience with Oracle databases

Nice to have
- Experience with Salesforce reporting
- Experience with Microsoft Power Apps
"""


def make_resume(client, text=RESUME_TEXT):
    res = client.post("/api/resumes", data={"text": text})
    assert res.status_code == 201, res.text
    return res.json()


def make_job(client, text=JOB_TEXT, title="Business Intelligence Developer",
             company="Example Corp"):
    res = client.post(
        "/api/jobs",
        json={"title": title, "company": company, "description": text},
    )
    assert res.status_code == 201, res.text
    return res.json()
