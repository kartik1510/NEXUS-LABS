"""Shared helpers for API tests (synthetic resumes only)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from httpx import Response

API = "/api/v1"
CANARY = "CANARY-zq81"

# Matches exactly: python, sql, postgresql, git, rest-apis, docker, testing (weights sum 0.85)
# and not: linux, ci-cd, agile.
BACKEND_RESUME = f"""Jane Doe - Backend developer
Skills: Python, SQL, PostgreSQL, Git
Built REST APIs and packaged them with Docker.
Wrote unit tests for every endpoint.
Hobbies: bird watching and chess {CANARY}
"""
BACKEND_RESUME_SCORE = 85.0


def post_analysis(
    client: TestClient,
    data: bytes,
    job_id: str = "junior-backend-engineer",
    filename: str = "resume.pdf",
    content_type: str = "application/pdf",
) -> Response:
    return client.post(
        f"{API}/analyses",
        files={"resume": (filename, data, content_type)},
        data={"job_id": job_id},
    )


def without_tips(body: dict) -> dict:
    """The body of a result without its tips.

    The tips are the one part a reload cannot show: they are computed from the resume text,
    which is never stored. Everything else must be identical between POST and GET.
    """
    return {key: value for key, value in body.items() if key != "tips"}
