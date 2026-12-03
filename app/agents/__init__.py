"""Agents: each one calls app.llm.complete() only, validates the JSON
it gets back, and falls back to a safe rule-based default rather than
crashing.
"""

from . import ats, jobs, jobsearch, matcher, resume

__all__ = ["resume", "jobs", "jobsearch", "matcher", "ats"]
