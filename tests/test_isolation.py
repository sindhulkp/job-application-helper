"""Auth isolation: user B cannot read, modify, or delete user A's
resumes, jobs, analyses, or applications, and cannot run match,
tailor, or cover-letter on A's ids.
"""

from conftest import JOB_TEXT, RESUME_TEXT, make_job, make_resume


def _seed_user_a(user_a):
    resume = make_resume(user_a, RESUME_TEXT)
    job = make_job(user_a, JOB_TEXT)
    match = user_a.post(
        "/api/match", json={"resume_id": resume["id"], "job_id": job["id"]}
    )
    assert match.status_code == 200, match.text
    application = user_a.post(
        "/api/applications",
        json={"job_id": job["id"], "resume_id": resume["id"],
              "status": "applied", "notes": "Applied on the company site"},
    )
    assert application.status_code == 201, application.text
    return resume, job, application.json()


def test_user_b_sees_empty_lists(user_a, user_b):
    _seed_user_a(user_a)
    assert user_b.get("/api/resumes").json() == []
    assert user_b.get("/api/jobs").json() == []
    assert user_b.get("/api/applications").json() == []


def test_user_b_cannot_read_user_a_resume_or_job(user_a, user_b):
    resume, job, _ = _seed_user_a(user_a)
    assert user_b.get(f"/api/resumes/{resume['id']}").status_code == 403
    assert user_b.get(f"/api/jobs/{job['id']}").status_code == 403


def test_user_b_cannot_delete_user_a_data(user_a, user_b):
    resume, job, application = _seed_user_a(user_a)
    assert user_b.delete(f"/api/resumes/{resume['id']}").status_code == 403
    assert user_b.delete(f"/api/jobs/{job['id']}").status_code == 403
    assert user_b.delete(
        f"/api/applications/{application['id']}").status_code == 403
    # Nothing was actually deleted: A still sees all of it.
    assert user_a.get(f"/api/resumes/{resume['id']}").status_code == 200
    assert user_a.get(f"/api/jobs/{job['id']}").status_code == 200
    assert user_a.get("/api/applications").json()[0]["id"] == application["id"]


def test_user_b_cannot_run_agents_on_user_a_ids(user_a, user_b):
    resume, job, _ = _seed_user_a(user_a)
    pair = {"resume_id": resume["id"], "job_id": job["id"]}
    assert user_b.post("/api/match", json=pair).status_code == 403
    assert user_b.post("/api/ats", json=pair).status_code == 403
    assert user_b.post("/api/tailor", json=pair).status_code == 403
    assert user_b.post("/api/cover-letter", json=pair).status_code == 403


def test_user_b_cannot_touch_user_a_applications(user_a, user_b):
    resume, job, application = _seed_user_a(user_a)
    assert user_b.patch(
        f"/api/applications/{application['id']}",
        json={"status": "offer"},
    ).status_code == 403
    # Creating an application on A's job or resume is also forbidden.
    assert user_b.post(
        "/api/applications",
        json={"job_id": job["id"], "status": "applied"},
    ).status_code == 403
    assert user_b.post(
        "/api/applications",
        json={"resume_id": resume["id"], "status": "applied"},
    ).status_code == 403
    # A's application is unchanged.
    current = user_a.get("/api/applications").json()[0]
    assert current["status"] == "applied"


def test_missing_ids_are_404_not_403(user_a):
    assert user_a.get("/api/resumes/999999").status_code == 404
    assert user_a.get("/api/jobs/999999").status_code == 404
    assert user_a.patch(
        "/api/applications/999999", json={"status": "offer"}
    ).status_code == 404
    assert user_a.delete("/api/applications/999999").status_code == 404


def test_unauthenticated_requests_are_401(client):
    assert client.get("/api/resumes").status_code == 401
    assert client.get("/api/applications").status_code == 401
    assert client.post("/api/demo/seed").status_code == 401
