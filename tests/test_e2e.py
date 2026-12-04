"""Mock-mode end-to-end flow: signup -> upload resume -> add job ->
search -> match -> ATS -> tailor -> cover letter -> tracker
create/update/delete -> demo seed -> demo clear.
"""

from conftest import JOB_TEXT, RESUME_TEXT, make_job, make_resume, signup


def test_full_flow_in_mock_mode(client):
    health = client.get("/health").json()
    assert health == {"ok": True, "llm": "mock"}

    user = signup(client, "flow@example.com")
    assert user["email"] == "flow@example.com"

    resume = make_resume(client, RESUME_TEXT)
    assert "sql" in [s.lower() for s in resume["parsed"]["skills"]]
    assert resume["parsed"]["experience"], "resume should parse experience"

    job = make_job(client, JOB_TEXT)
    assert job["extracted"]["requirements"], "job should extract requirements"

    search = client.get("/api/jobs/search", params={"q": "data analyst"})
    assert search.status_code == 200
    # Sprint 5: with no provider key, search returns no listings and
    # every source reports unavailable — never sample listings.
    assert search.json()["results"] == []
    assert search.json()["sources"] == {
        name: "unavailable" for name in
        ("LinkedIn", "Indeed", "Glassdoor", "Dice", "ZipRecruiter", "Adzuna")
    }
    assert search.json()["source_details"]["Dice"]["status"] == "unavailable"

    pair = {"resume_id": resume["id"], "job_id": job["id"]}

    match = client.post("/api/match", json=pair)
    assert match.status_code == 200
    assert 0 <= match.json()["score"] <= 100
    assert "Oracle" in " ".join(match.json()["gaps"])

    ats = client.post("/api/ats", json=pair)
    assert ats.status_code == 200
    assert ats.json()["tips"]

    tailor = client.post("/api/tailor", json=pair)
    assert tailor.status_code == 200
    assert tailor.json()["tailored_cv"]
    assert tailor.json()["changes"] is not None

    letter = client.post("/api/cover-letter", json=dict(pair, tone="friendly"))
    assert letter.status_code == 200
    assert letter.json()["letter"].strip()

    # Tracker: create, filter, update, delete.
    created = client.post(
        "/api/applications",
        json={"job_id": job["id"], "resume_id": resume["id"],
              "status": "applied", "deadline": "2026-12-20",
              "notes": "Applied on the company site"},
    )
    assert created.status_code == 201, created.text
    application = created.json()
    assert application["job_title"] == job["title"]
    assert application["status"] == "applied"

    listed = client.get("/api/applications").json()
    assert [a["id"] for a in listed] == [application["id"]]

    filtered = client.get("/api/applications", params={"status": "offer"})
    assert filtered.json() == []
    filtered = client.get("/api/applications", params={"status": "applied"})
    assert len(filtered.json()) == 1

    updated = client.patch(
        f"/api/applications/{application['id']}",
        json={"status": "interviewing", "notes": "Phone screen booked"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "interviewing"
    assert updated.json()["notes"] == "Phone screen booked"

    deleted = client.delete(f"/api/applications/{application['id']}")
    assert deleted.status_code == 200
    assert client.get("/api/applications").json() == []

    # Tracker validation: bad status is rejected.
    bad = client.post(
        "/api/applications", json={"status": "maybe"})
    assert bad.status_code == 400
    bad = client.post(
        "/api/applications",
        json={"job_id": 999999, "status": "applied"})
    assert bad.status_code == 404


def test_demo_seed_and_clear(client):
    signup(client, "demo@example.com")

    seeded = client.post("/api/demo/seed")
    assert seeded.status_code == 201, seeded.text
    data = seeded.json()
    assert data["seeded"] is True
    assert len(data["resumes"]) == 1
    assert len(data["jobs"]) == 3
    assert data["resumes"][0]["demo"] is True
    assert all(job["demo"] is True for job in data["jobs"])
    assert "NEORSD" in data["jobs"][0]["company"]
    assert "$72,700" in data["jobs"][0]["description"]

    # Seeding again does not duplicate anything.
    again = client.post("/api/demo/seed")
    assert again.json()["seeded"] is False
    assert len(client.get("/api/resumes").json()) == 1
    assert len(client.get("/api/jobs").json()) == 3

    # Demo rows are usable: match the demo resume against a demo job,
    # and track a demo job.
    demo_resume = client.get("/api/resumes").json()[0]
    demo_job = client.get("/api/jobs").json()[0]
    match = client.post(
        "/api/match",
        json={"resume_id": demo_resume["id"], "job_id": demo_job["id"]},
    )
    assert match.status_code == 200
    tracked = client.post(
        "/api/applications",
        json={"job_id": demo_job["id"], "status": "applied"},
    )
    assert tracked.status_code == 201
    assert tracked.json()["demo"] is True

    cleared = client.post("/api/demo/clear")
    assert cleared.status_code == 200
    removed = cleared.json()["removed"]
    assert removed["resumes"] == 1
    assert removed["jobs"] == 3
    assert removed["applications"] == 1
    assert client.get("/api/resumes").json() == []
    assert client.get("/api/jobs").json() == []
    assert client.get("/api/applications").json() == []

    # Clearing again is a no-op, not an error.
    cleared_again = client.post("/api/demo/clear")
    assert cleared_again.json()["removed"] == {
        "resumes": 0, "jobs": 0, "applications": 0,
    }


def test_demo_seed_is_per_user(client, user_b):
    signup(client, "owner@example.com")
    client.post("/api/demo/seed")
    assert len(client.get("/api/resumes").json()) == 1
    # The other user has no demo data and clearing affects only them.
    assert user_b.get("/api/resumes").json() == []
    user_b.post("/api/demo/clear")
    assert len(client.get("/api/resumes").json()) == 1
