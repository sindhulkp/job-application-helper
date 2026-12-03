"""Seed demo data: one demo resume and three demo jobs.

The demo resume is modelled on a real data-analyst profile (roles,
skills, education) with all contact details removed — no name, no
phone, no email, no address. The first demo job is a real public
posting (NEORSD Business Intelligence Developer I, Cleveland, with
its published salary range). The other two are realistic samples
modelled on real postings the user has seen on the boards, and every
demo row is labelled "Demo data" in the UI. Nothing here is lorem
ipsum, and no invented employer is presented as a real posting.
"""

DEMO_RESUME_FILENAME = "demo-resume.txt"

DEMO_RESUME_TEXT = """Data Analyst — Demo Resume
(Contact details removed — this is sample data for trying the app.)

Summary
Data analyst with over five years of experience turning raw data into
reports and dashboards that teams actually use. Strong in SQL and
Python, with hands-on Power BI work and a master's degree in Computer
Science.

Skills
SQL, Python, Power BI, DAX, Excel, ETL, data modelling, Tableau, Git,
GitHub, Agile, communication, problem solving

Experience
Fraud Risk Analyst — Coinbase, Jan 2025 - Present
- Built fraud-risk dashboards in Power BI for leadership reviews
- Defined KPIs and wrote requirements for risk reporting
- Analysed transaction patterns in SQL to flag risky behaviour

Data Analyst — Darwinbox, Mar 2023 - Jul 2024
- Built Power BI semantic models and DAX measures for HR reporting
- Created stakeholder reports used by teams across the company
- Cleaned and modelled HR data with SQL and Excel

Data Analyst — Innovate Logic, Mar 2021 - Feb 2023
- Built SQL and Python ETL pipelines feeding ERP reports
- Designed dimensional models for sales and finance data
- Automated weekly reporting in Excel and SQL

Education
M.S. Computer Science, Florida Atlantic University, Aug 2026
B.S. Computer Science
"""

# Each job: title, company, url (None when there is no verified direct
# link), and a description written like the real posting.
DEMO_JOBS = [
    {
        "title": "Business Intelligence Developer I",
        "company": "Northeast Ohio Regional Sewer District (NEORSD)",
        "url": None,
        "description": """Business Intelligence Developer I — Northeast Ohio Regional
Sewer District (NEORSD), Cleveland, OH (Hybrid)
Salary: $72,700 – $90,875 per year

About the role
The Business Intelligence Developer I builds reports, dashboards,
and data models that help the District run its water and sewer
operations. You will work with business users to turn their questions
into reliable, well-documented reporting.

What you will do
- Build and maintain Power BI reports and dashboards for departments
  across the District.
- Write SQL queries and stored procedures against the data warehouse.
- Build and support ETL processes that move data from source systems
  into reporting tables.
- Document data definitions and train users on new reports.

Requirements
- Bachelor's degree in Computer Science, Information Systems, or a
  related field.
- At least 2 years of experience building reports and dashboards.
- Strong SQL skills and experience with a BI tool such as Power BI.
- Experience with ETL tools and data warehousing concepts.

Nice to have
- Experience with Oracle databases and PL/SQL.
- Experience with Salesforce reporting.
- Experience with Microsoft Power Apps or Power Automate.
- Familiarity with Python for data work.

Apply through the NEORSD Career Home site. This is a real public
posting; the salary range above is the published range.""",
    },
    {
        "title": "Business Intelligence Analyst I",
        "company": "TK Elevator",
        "url": None,
        "description": """Business Intelligence Analyst I — TK Elevator, Atlanta, GA
(Hybrid)

About the role
The Business Intelligence Analyst I supports the business with
reports, dashboards, and analysis, turning operational data into
answers managers can act on.

What you will do
- Develop Power BI dashboards and paginated reports for operations
  and finance teams.
- Analyse large datasets in SQL to find trends and explain variances.
- Partner with stakeholders to define metrics and reporting needs.
- Maintain data quality checks and document report logic.

Requirements
- Bachelor's degree in a quantitative or business field.
- 2+ years of experience in business intelligence or data analysis.
- Strong SQL skills and experience with Power BI or Tableau.
- Advanced Excel skills, including pivot tables and lookups.

Nice to have
- Experience with Snowflake or another cloud data warehouse.
- Experience with Python or DAX.
- Familiarity with ETL tools such as SSIS.

Sample listing modelled on a real posting seen on the job boards.""",
    },
    {
        "title": "Analyst, Business Intelligence",
        "company": "Carnival Cruise Line",
        "url": None,
        "description": """Analyst, Business Intelligence — Carnival Cruise Line,
Miami, FL (Hybrid)

About the role
The Business Intelligence Analyst builds reporting and analysis that
support revenue, guest experience, and operations decisions across
the cruise business.

What you will do
- Build Tableau and Power BI dashboards for revenue and operations
  teams.
- Write SQL queries to pull and validate data from the warehouse.
- Prepare weekly and monthly reporting packs for leadership.
- Investigate data issues and work with data engineering to fix them.

Requirements
- Bachelor's degree in Computer Science, Statistics, Business, or a
  related field.
- 2+ years of experience as a data or BI analyst.
- Strong SQL and Excel skills; experience with Tableau or Power BI.
- Clear written and verbal communication skills.

Nice to have
- Experience with Python or R for analysis.
- Experience in travel, hospitality, or consumer analytics.
- Knowledge of data modelling and ETL concepts.

Sample listing modelled on a real posting seen on the job boards.""",
    },
]
