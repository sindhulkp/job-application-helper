"""Matching logic on fixed fixtures: score, gaps, evidence, and the
must-have weighting (a missed must-have costs more than a missed
nice-to-have).
"""

from app.agents.matcher import match_resume_job

RESUME_TEXT = """Data Analyst
Skills: SQL, Python, Power BI, Excel
Experience
Data Analyst — Example Corp, Jan 2021 - Present
- Built Power BI dashboards for weekly sales reporting
- Wrote SQL queries to pull data from the warehouse
- Automated Excel reports with Python
"""

PARSED = {
    "skills": ["sql", "python", "power bi", "excel"],
    "experience": [],
    "education": [],
    "summary": "",
}


def _extracted(requirements, must_haves, keywords):
    return {
        "requirements": requirements,
        "must_haves": must_haves,
        "keywords": keywords,
        "summary": "",
    }


def test_score_counts_must_haves_double():
    """Missed must-have (Oracle, weight 2) hurts more than a missed
    nice-to-have: 3 of 5 weighted points covered -> score 60."""
    extracted = _extracted(
        requirements=[
            "Strong SQL skills",
            "Experience with Power BI",
            "Experience with Oracle databases",
        ],
        must_haves=[
            "Strong SQL skills",
            "Experience with Oracle databases",
        ],
        keywords=["SQL", "Power BI", "Oracle"],
    )
    result = match_resume_job(RESUME_TEXT, PARSED, extracted)
    assert result["score"] == 60
    assert "Experience with Oracle databases" in result["gaps"]
    assert "Keyword not shown on resume: Oracle" in result["gaps"]


def test_covering_the_must_have_lifts_the_score():
    """Same resume, only a nice-to-have missed: the covered must-have
    (SQL, weight 2) plus Power BI (weight 1) give 3 of 4 -> 75."""
    extracted = _extracted(
        requirements=[
            "Strong SQL skills",
            "Experience with Power BI",
            "Experience with Snowflake",
        ],
        must_haves=["Strong SQL skills"],
        keywords=["SQL", "Power BI", "Snowflake"],
    )
    result = match_resume_job(RESUME_TEXT, PARSED, extracted)
    assert result["score"] == 75
    assert "Experience with Snowflake" in result["gaps"]


def test_evidence_quotes_real_resume_lines_only():
    extracted = _extracted(
        requirements=["Strong SQL skills", "Experience with Power BI"],
        must_haves=[],
        keywords=["SQL", "Power BI"],
    )
    result = match_resume_job(RESUME_TEXT, PARSED, extracted)
    assert result["score"] == 100
    assert result["evidence"]
    for item in result["evidence"]:
        for line in item["resume_lines"]:
            assert line in RESUME_TEXT


def test_empty_job_scores_zero_with_no_crash():
    result = match_resume_job(RESUME_TEXT, PARSED, _extracted([], [], []))
    assert result["score"] == 0
    assert result["gaps"] == []
    assert result["evidence"] == []
