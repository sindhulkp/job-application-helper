"""Sprint 5: full-name sign-up, password recovery, onboarding,
DOCX resumes, multi-agent discovery, and account management."""

import io
import os

import pytest
from docx import Document

from app.agents import discovery as discovery_agent
from conftest import JOB_TEXT, RESUME_TEXT, make_job, make_resume, signup


def _docx_bytes(text_lines):
    doc = Document()
    for line in text_lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# --- auth: full name, validation -------------------------------------------

def test_signup_requires_full_name_and_matching_passwords(client):
    base = {"email": "new@example.com", "password": "password123"}
    res = client.post("/api/auth/signup", json=base)
    assert res.status_code == 422  # full_name + confirm_password missing

    res = client.post("/api/auth/signup", json={
        **base, "full_name": "Ada Lovelace",
        "confirm_password": "different123"})
    assert res.status_code == 400
    assert "do not match" in res.json()["detail"]

    res = client.post("/api/auth/signup", json={
        "email": "new@example.com", "password": "short",
        "full_name": "Ada Lovelace", "confirm_password": "short"})
    assert res.status_code == 400
    assert "8 characters" in res.json()["detail"]

    res = client.post("/api/auth/signup", json={
        **base, "full_name": "Ada Lovelace",
        "confirm_password": "password123"})
    assert res.status_code == 201
    assert res.json()["full_name"] == "Ada Lovelace"
    assert res.json()["email"] == "new@example.com"

    # Duplicate email is rejected.
    res = client.post("/api/auth/signup", json={
        **base, "full_name": "Someone Else",
        "confirm_password": "password123"})
    assert res.status_code == 400


def test_me_returns_full_name(client):
    signup(client, "named@example.com", full_name="Grace Hopper")
    me = client.get("/api/auth/me").json()
    assert me["full_name"] == "Grace Hopper"


# --- password recovery ------------------------------------------------------

def test_forgot_and_reset_flow(client, monkeypatch):
    signup(client, "reset@example.com")
    # Dev mode only: the token is returned so the flow can be tested
    # without an email service. It is off by default.
    monkeypatch.setenv("APP_RESET_TOKEN_IN_RESPONSE", "1")
    forgot = client.post(
        "/api/auth/forgot-password", json={"email": "reset@example.com"})
    assert forgot.status_code == 200
    token = forgot.json().get("reset_token")
    assert token, "dev mode should return the reset token"

    # Unknown email still returns ok (no user enumeration).
    unknown = client.post(
        "/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert "reset_token" not in unknown.json()

    reset = client.post("/api/auth/reset-password", json={
        "token": token, "password": "newpassword123",
        "confirm_password": "newpassword123"})
    assert reset.status_code == 200

    # Single-use: the same token fails the second time.
    again = client.post("/api/auth/reset-password", json={
        "token": token, "password": "anotherpass123",
        "confirm_password": "anotherpass123"})
    assert again.status_code == 400

    # The new password works; the old one does not.
    fresh = client.post("/api/auth/login", json={
        "email": "reset@example.com", "password": "newpassword123"})
    assert fresh.status_code == 200
    old = client.post("/api/auth/login", json={
        "email": "reset@example.com", "password": "password123"})
    assert old.status_code == 401


def test_reset_with_bad_token_fails(client):
    res = client.post("/api/auth/reset-password", json={
        "token": "not-a-real-token", "password": "newpassword123",
        "confirm_password": "newpassword123"})
    assert res.status_code == 400


def test_forgot_without_dev_mode_returns_no_token(client):
    signup(client, "quiet@example.com")
    res = client.post(
        "/api/auth/forgot-password", json={"email": "quiet@example.com"})
    assert res.status_code == 200
    assert "reset_token" not in res.json()


# --- onboarding --------------------------------------------------------------

def test_onboarding_save_get_and_prefill(client):
    signup(client, "onboard@example.com")
    assert client.get("/api/onboarding").json() == {
        "locations": [], "work_arrangements": [],
        "employment_types": [], "roles": [], "completed": False,
    }
    saved = client.put("/api/onboarding", json={
        "locations": ["Cleveland, OH", "Remote"],
        "work_arrangements": ["Remote", "Hybrid"],
        "employment_types": ["Full-time", "Internship"],
        "roles": ["AI Engineer", "AI Intern"],
        "completed": True,
    })
    assert saved.status_code == 200
    assert saved.json()["locations"] == ["Cleveland, OH", "Remote"]
    assert saved.json()["completed"] is True
    # GET prefills what was saved.
    assert client.get("/api/onboarding").json() == saved.json()


def test_onboarding_rejects_invalid_choices(client):
    signup(client, "picky@example.com")
    saved = client.put("/api/onboarding", json={
        "locations": ["Boca Raton, FL"],
        "work_arrangements": ["Remote", "Teleport"],
        "employment_types": ["Full-time", "Wizard"],
        "roles": ["Prompt Engineer"],
        "completed": False,
    })
    assert saved.status_code == 200
    assert saved.json()["work_arrangements"] == ["Remote"]
    assert saved.json()["employment_types"] == ["Full-time"]


def test_role_suggestions_follow_employment_type(client):
    signup(client, "roles@example.com")
    res = client.get("/api/onboarding/role-suggestions",
                     params={"employment_types": "Full-time,Internship"})
    assert res.status_code == 200
    suggestions = res.json()["suggestions"]
    assert "Agentic AI Engineer" in suggestions
    assert "AI Intern" in suggestions
    assert "AI Developer" not in suggestions  # Contract only


def test_onboarding_is_per_user(client, user_b):
    signup(client, "owner2@example.com")
    client.put("/api/onboarding", json={
        "locations": ["Miami, FL"], "work_arrangements": ["Remote"],
        "employment_types": ["Contract"], "roles": ["AI Developer"],
        "completed": True,
    })
    assert user_b.get("/api/onboarding").json()["roles"] == []
    assert user_b.get("/api/onboarding").json()["completed"] is False


# --- DOCX resume -------------------------------------------------------------

def test_docx_resume_upload_parses_sections(client):
    signup(client, "docx@example.com")
    data = _docx_bytes([
        "Data Analyst",
        "Skills",
        "SQL, Python, Power BI",
        "Experience",
        "Data Analyst — Example Corp, Jan 2021 - Present",
        "- Built Power BI dashboards",
        "Education",
        "B.S. Computer Science",
        "Certifications",
        "AWS Certified Cloud Practitioner",
        "Projects",
        "Job Search Tracker — n8n workflow",
    ])
    res = client.post(
        "/api/resumes",
        files={"file": ("resume.docx", data,
                        "application/vnd.openxmlformats-officedocument"
                        ".wordprocessingml.document")},
    )
    assert res.status_code == 201, res.text
    parsed = res.json()["parsed"]
    assert "sql" in parsed["skills"]
    assert parsed["certifications"] == ["AWS Certified Cloud Practitioner"]
    assert parsed["projects"] == ["Job Search Tracker — n8n workflow"]
    assert parsed["education"] == ["B.S. Computer Science"]


# --- discovery ---------------------------------------------------------------

def _setup_discoverable_user(client, email="disc@example.com"):
    signup(client, email)
    make_resume(client, RESUME_TEXT)
    client.put("/api/onboarding", json={
        "locations": ["Cleveland, OH"],
        "work_arrangements": ["Remote", "Hybrid"],
        "employment_types": ["Full-time"],
        "roles": ["Data Analyst"],
        "completed": True,
    })


def test_discover_needs_resume_and_roles(client):
    signup(client, "empty@example.com")
    res = client.post("/api/discover", json={})
    assert res.status_code == 400
    assert "resume" in res.json()["detail"]

    make_resume(client, RESUME_TEXT)
    res = client.post("/api/discover", json={})
    assert res.status_code == 400
    assert "role" in res.json()["detail"]


def test_discover_no_key_returns_empty_with_source_statuses(client):
    _setup_discoverable_user(client)
    res = client.post("/api/discover", json={})
    assert res.status_code == 200
    data = res.json()
    # No provider key: no invented listings, every source explained.
    assert data["results"] == []
    assert data["total_found"] == 0
    assert data["roles"] == ["Data Analyst"]
    assert data["sources"]["Dice"]["status"] == "unavailable"
    assert "no public official API" in data["sources"]["Dice"]["detail"]
    assert data["sources"]["LinkedIn"]["status"] == "unavailable"
    assert data["verification"]["checked"] == 0


def test_verify_jobs_dedupes_and_drops_bad_links():
    jobs = [
        {"title": "Data Analyst", "company": "Acme",
         "url": "https://example.com/jobs/1", "source": "LinkedIn"},
        {"title": "Data Analyst", "company": "Acme",
         "url": "https://example.com/jobs/1", "source": "Indeed"},
        {"title": "Data Analyst", "company": "Acme",
         "url": "not a url", "source": "Adzuna"},
        {"title": "Chef", "company": "Bistro",
         "url": "https://example.com/jobs/2", "source": "Adzuna"},
    ]
    kept, report = discovery_agent._verify_jobs(jobs, ["Data Analyst"])
    assert len(kept) == 1
    assert kept[0]["url"] == "https://example.com/jobs/1"
    assert report == {"checked": 4, "kept": 1, "removed_duplicates": 1,
                      "removed_invalid_links": 1, "removed_off_role": 1}


def test_apply_filters_and_sorting():
    jobs = [
        {"title": "Data Analyst", "company": "A", "location": "Cleveland, OH",
         "source": "LinkedIn", "match_score": 80, "posted_at": "2026-12-01T00:00:00Z",
         "employment_type": "FULL_TIME", "work_arrangement": "Remote"},
        {"title": "AI Engineer", "company": "B", "location": "Miami, FL",
         "source": "Adzuna", "match_score": 95, "posted_at": "2026-12-03T00:00:00Z",
         "employment_type": "FULL_TIME", "work_arrangement": "On-site"},
        {"title": "Data Analyst", "company": "C", "location": "Remote",
         "source": "Indeed", "match_score": 55, "posted_at": "2026-11-20T00:00:00Z",
         "employment_type": "CONTRACT", "work_arrangement": "Remote"},
    ]
    assert [j["company"] for j in discovery_agent.apply_filters(jobs, {})] == ["B", "A", "C"]
    assert [j["company"] for j in discovery_agent.apply_filters(
        jobs, {"sort": "recent"})] == ["B", "A", "C"]
    assert [j["company"] for j in discovery_agent.apply_filters(
        jobs, {"min_match": 70})] == ["B", "A"]
    assert [j["company"] for j in discovery_agent.apply_filters(
        jobs, {"role": "data analyst"})] == ["A", "C"]
    assert [j["company"] for j in discovery_agent.apply_filters(
        jobs, {"work_arrangement": "Remote"})] == ["A", "C"]
    assert [j["company"] for j in discovery_agent.apply_filters(
        jobs, {"source": "Adzuna"})] == ["B"]
    assert [j["company"] for j in discovery_agent.apply_filters(
        jobs, {"posted_after": "2026-11-25"})] == ["B", "A"]


# --- profile & account -------------------------------------------------------

def test_profile_update_and_delete_account(client):
    signup(client, "profile@example.com", full_name="Old Name")
    updated = client.patch("/api/profile", json={"full_name": "New Name"})
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "New Name"

    deleted = client.delete("/api/account")
    assert deleted.status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    # The account is gone: signing up again with the same email works.
    again = client.post("/api/auth/signup", json={
        "email": "profile@example.com", "password": "password123",
        "confirm_password": "password123", "full_name": "New Name"})
    assert again.status_code == 201


def test_delete_account_removes_only_that_user(client, user_b):
    signup(client, "gone@example.com")
    make_resume(client, RESUME_TEXT)
    client.delete("/api/account")
    assert user_b.get("/api/resumes").json() == []
    # The other user's signup still works (DB intact).
    assert user_b.get("/api/auth/me").status_code == 200
