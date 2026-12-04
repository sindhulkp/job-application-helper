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
    """Missed must-have (Oracle) still hurts, under the Sprint 5
    weights: skills 66.7 (2 of 3 keywords) + experience 50 (1 of 2
    experience requirements) + responsibilities 66.7 (2 of 3) +
    education 50 (no education listed in this fixture) + preferred
    100 (the one nice-to-have, Power BI, is covered) -> 63."""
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
    assert result["score"] == 63
    assert result["category"] == "Moderate Match"
    assert result["components"] == {
        "skills": 66.7, "experience": 50.0, "responsibilities": 66.7,
        "education": 50.0, "preferred": 100.0,
    }
    assert result["matching_skills"] == ["SQL", "Power BI"]
    assert result["missing_skills"] == ["Oracle"]
    assert "Experience with Oracle databases" in result["gaps"]
    assert "Keyword not shown on resume: Oracle" in result["gaps"]
    assert "Estimated compatibility" in result["score_note"]


def test_covering_the_must_have_lifts_the_score():
    """Same resume, only a nice-to-have missed (Snowflake): skills
    66.7 + experience 50 + responsibilities 66.7 + education 50 +
    preferred 50 (1 of 2 nice-to-haves covered) -> 60."""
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
    assert result["score"] == 60
    assert result["category"] == "Moderate Match"
    assert "Experience with Snowflake" in result["gaps"]


def test_evidence_quotes_real_resume_lines_only():
    extracted = _extracted(
        requirements=["Strong SQL skills", "Experience with Power BI"],
        must_haves=[],
        keywords=["SQL", "Power BI"],
    )
    result = match_resume_job(RESUME_TEXT, PARSED, extracted)
    # Everything is covered except the education component (this
    # fixture lists no education): 40 + 25 + 20 + 5 + 5 = 95.
    assert result["score"] == 95
    assert result["category"] == "Excellent Match"
    assert result["evidence"]
    for item in result["evidence"]:
        for line in item["resume_lines"]:
            assert line in RESUME_TEXT


def test_empty_job_scores_zero_with_no_crash():
    result = match_resume_job(RESUME_TEXT, PARSED, _extracted([], [], []))
    assert result["score"] == 0
    assert result["category"] == "Low Match"
    assert result["components"] == {
        "skills": 0.0, "experience": 0.0, "responsibilities": 0.0,
        "education": 0.0, "preferred": 0.0,
    }
    assert result["gaps"] == []
    assert result["evidence"] == []


def test_perfect_match_with_education_scores_100():
    """A resume that lists education too scores full marks when the
    job's requirements and keywords are all covered."""
    parsed = {**PARSED, "education": ["B.S. Computer Science"]}
    extracted = _extracted(
        requirements=["Strong SQL skills", "Experience with Power BI"],
        must_haves=[],
        keywords=["SQL", "Power BI"],
    )
    result = match_resume_job(RESUME_TEXT, parsed, extracted)
    assert result["score"] == 100
    assert result["category"] == "Excellent Match"
    assert result["missing_skills"] == []
    assert "40% skills (100.0%)" in result["explanation"]


def test_score_categories():
    from app.agents.matcher import score_category
    assert score_category(100) == "Excellent Match"
    assert score_category(90) == "Excellent Match"
    assert score_category(89) == "Strong Match"
    assert score_category(80) == "Strong Match"
    assert score_category(79) == "Good Match"
    assert score_category(70) == "Good Match"
    assert score_category(69) == "Moderate Match"
    assert score_category(60) == "Moderate Match"
    assert score_category(59) == "Low Match"
    assert score_category(0) == "Low Match"
