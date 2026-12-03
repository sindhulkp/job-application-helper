"""Regression test for a real bug fixed in Sprint 3: the cover
letter once echoed the raw job description into its opening
paragraph, so skills that appear only in the job description (and
not in the resume) ended up in the letter. A letter must only ever
claim skills the resume actually shows.
"""

from app.agents.cover import write_cover_letter
from conftest import JOB_TEXT, RESUME_TEXT, make_job, make_resume

# Skills the job asks for that the candidate does NOT have.
JD_ONLY_SKILLS = ("oracle", "salesforce", "power apps")


def _parsed_and_extracted():
    parsed = {
        "skills": ["sql", "python", "power bi", "dax", "excel"],
        "experience": [
            {
                "title": "Data Analyst",
                "company": "Example Corp",
                "dates": "Jan 2021 - Present",
                "bullets": ["Built Power BI dashboards for weekly sales reporting"],
            }
        ],
        "education": ["B.S. Computer Science"],
        "summary": "Data analyst with five years of experience.",
    }
    extracted = {
        "requirements": [
            "Strong SQL skills and experience with Power BI",
            "Experience with Oracle databases",
            "Experience with Salesforce reporting",
            "Experience with Microsoft Power Apps",
        ],
        "must_haves": [
            "Strong SQL skills and experience with Power BI",
            "Experience with Oracle databases",
        ],
        "keywords": ["SQL", "Power BI", "Oracle", "Salesforce", "Power Apps"],
        "summary": "Business Intelligence Developer role",
    }
    return parsed, extracted


def test_rule_based_letter_never_claims_jd_only_skills():
    parsed, extracted = _parsed_and_extracted()
    for tone in ("professional", "friendly", "concise"):
        letter = write_cover_letter(
            RESUME_TEXT, parsed, extracted,
            job_title="Business Intelligence Developer",
            company="Example Corp", tone=tone,
        )["letter"]
        lowered = letter.lower()
        for skill in JD_ONLY_SKILLS:
            assert skill not in lowered, (
                f"tone={tone}: letter claims '{skill}', which is only "
                "in the job description, not the resume"
            )
        # The letter still names the role and the company.
        assert "business intelligence developer" in lowered
        assert "example corp" in lowered


def test_letter_does_not_echo_the_job_description():
    parsed, extracted = _parsed_and_extracted()
    letter = write_cover_letter(
        RESUME_TEXT, parsed, extracted,
        job_title="Business Intelligence Developer",
        company="Example Corp",
    )["letter"]
    # Whole requirement lines from the JD must not appear verbatim.
    for requirement in extracted["requirements"]:
        assert requirement.lower() not in letter.lower()


def test_cover_letter_endpoint_regression(client):
    """Same check through the API, in mock mode."""
    from conftest import signup

    signup(client, "letter@example.com")
    resume = make_resume(client, RESUME_TEXT)
    job = make_job(client, JOB_TEXT)
    res = client.post(
        "/api/cover-letter",
        json={"resume_id": resume["id"], "job_id": job["id"]},
    )
    assert res.status_code == 200
    letter = res.json()["letter"].lower()
    for skill in JD_ONLY_SKILLS:
        assert skill not in letter, (
            f"cover letter claims '{skill}', which is only in the job "
            "description, not the resume"
        )
