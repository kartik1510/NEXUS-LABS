"""The sample resumes in ``samples/`` keep demonstrating what the README says they demonstrate."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api.helpers import API

SAMPLES = Path(__file__).resolve().parents[3] / "samples"

# file -> (best role, expected coverage for that role, allowed difference in points)
EXPECTED = {
    "01-backend-strong.pdf": ("junior-backend-engineer", 100, 2),
    "02-backend-student-paraphrased.pdf": ("junior-backend-engineer", 70, 3),
    "03-data-analyst.pdf": ("data-analyst", 100, 2),
    "04-frontend-developer.docx": ("frontend-developer", 100, 2),
    "05-ml-engineer.pdf": ("ml-ai-engineer", 97, 3),
    "06-needs-work.pdf": ("junior-backend-engineer", 40, 5),
}


def upload(name: str) -> tuple[str, bytes, str]:
    return (name, (SAMPLES / name).read_bytes(), "application/octet-stream")


def test_every_sample_file_is_listed_here() -> None:
    on_disk = {path.name for path in SAMPLES.iterdir() if path.suffix in {".pdf", ".docx"}}

    assert on_disk == set(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_the_best_role_and_its_coverage(client: TestClient, name: str) -> None:
    role, expected, tolerance = EXPECTED[name]

    response = client.post(f"{API}/analyses/rank-roles", files={"resume": upload(name)})

    assert response.status_code == 200, response.text
    best = response.json()[0]
    assert best["job_id"] == role
    assert abs(best["score"] - expected) <= tolerance


def test_negated_skills_are_not_counted_but_a_hobby_line_is(client: TestClient) -> None:
    response = client.post(
        f"{API}/analyses",
        files={"resume": upload("06-needs-work.pdf")},
        data={"job_id": "junior-backend-engineer"},
    )

    status = {s["skill_id"]: s["status"] for s in response.json()["skills"]}
    assert status["docker"] == "potentially_missing"  # "I have no experience with Docker"
    assert status["sql"] == "potentially_missing"  # "Not familiar with SQL yet"
    assert status["python"] == "matched"  # a keyword in the interests line still counts: the
    assert status["linux"] == "matched"  # known limit of keyword matching, shown on purpose


def test_the_word_sample_is_read_as_a_word_file(client: TestClient) -> None:
    response = client.post(
        f"{API}/analyses",
        files={"resume": upload("04-frontend-developer.docx")},
        data={"job_id": "frontend-developer"},
    )

    assert response.status_code == 200
    status = {s["skill_id"]: s["status"] for s in response.json()["skills"]}
    assert status["react"] == "matched"
    assert status["typescript"] == "matched"
