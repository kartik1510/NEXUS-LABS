"""GET /jobs and GET /jobs/{id}."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient

from tests.api.helpers import API


def test_list_jobs(client: TestClient) -> None:
    response = client.get(f"{API}/jobs")

    assert response.status_code == 200
    jobs = response.json()
    assert {j["id"] for j in jobs} == {
        "junior-backend-engineer",
        "data-analyst",
        "frontend-developer",
        "full-stack-developer",
        "ml-ai-engineer",
        "devops-engineer",
    }
    assert all(j["title"] and j["skill_count"] > 0 for j in jobs)


def test_job_detail_lists_required_skills_with_weights(client: TestClient) -> None:
    response = client.get(f"{API}/jobs/junior-backend-engineer")

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Junior Backend Engineer"
    weights = {r["skill_id"]: r["weight"] for r in body["required"]}
    assert weights["python"] == 0.25
    assert math.isclose(sum(weights.values()), 1.0, abs_tol=1e-9)
    assert all(r["name"] and r["category"] for r in body["required"])


def test_unknown_job_is_unknown_job(client: TestClient) -> None:
    response = client.get(f"{API}/jobs/nope")

    assert response.status_code == 404
    assert set(response.json()) == {"code", "message"}
    assert response.json()["code"] == "unknown_job"
