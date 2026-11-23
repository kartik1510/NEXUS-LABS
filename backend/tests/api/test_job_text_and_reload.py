"""Phase B API: paste a job description, reload by id, delete, and the skills list."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.db.models import AnalysisRow, AnalysisSkillEvidenceRow
from app.main import create_app
from tests.api.helpers import API, BACKEND_RESUME, CANARY, post_analysis, without_tips
from tests.files import make_pdf

JD = (
    "We need a developer with Python, SQL and Docker. "
    "Experience with Kubernetes is a plus. No Java required."
)


def post_job_text(client: TestClient, job_text: str, resume: bytes | None = None):  # type: ignore[no-untyped-def]
    return client.post(
        f"{API}/analyses",
        files={"resume": ("r.pdf", resume or make_pdf([BACKEND_RESUME]), "application/pdf")},
        data={"job_text": job_text},
    )


class Clock:
    def __init__(self) -> None:
        self.value = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.value


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def timed_client(data_dir: Path, clock: Clock) -> Iterator[tuple[TestClient, FastAPI]]:
    settings = Settings(
        _env_file=None, database_url="sqlite://", data_dir=data_dir, resume_ttl_hours=24
    )
    app = create_app(settings, now=clock)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, app


def test_a_pasted_job_description_becomes_the_role(client: TestClient) -> None:
    response = post_job_text(client, JD)

    assert response.status_code == 200
    body = response.json()
    assert body["job_id"] == "custom"
    assert body["job_title"] == "Pasted job description"
    by_id = {s["skill_id"]: s for s in body["skills"]}
    assert set(by_id) == {"python", "sql", "docker", "kubernetes"}  # Java is negated in the posting
    assert all(s["weight"] == pytest.approx(0.25) for s in by_id.values())
    assert {k for k, s in by_id.items() if s["status"] == "matched"} == {"python", "sql", "docker"}
    assert body["score"] == pytest.approx(75.0)
    assert [g["skill_id"] for g in body["gaps"]] == ["kubernetes"]


def test_a_job_description_with_no_known_skills_is_an_unknown_job(client: TestClient) -> None:
    response = post_job_text(client, "We are looking for someone friendly who enjoys gardening.")

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_job"
    assert set(response.json()) == {"code", "message"}


@pytest.mark.parametrize(
    "form",
    [
        {},
        {"job_id": "data-analyst", "job_text": JD},
        {"job_text": "   \n  "},
        {"job_text": "x" * 20_001},
    ],
    ids=["neither", "both", "blank", "too-long"],
)
def test_exactly_one_non_blank_role_source_is_required(
    client: TestClient, form: dict[str, str]
) -> None:
    response = client.post(
        f"{API}/analyses",
        files={"resume": ("r.pdf", make_pdf([BACKEND_RESUME]), "application/pdf")},
        data=form,
    )

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"
    assert CANARY not in response.text


def test_the_job_description_text_is_neither_stored_nor_logged(
    client: TestClient, app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    response = post_job_text(client, f"{JD} {CANARY}-JD")

    assert response.status_code == 200
    assert "-JD" not in response.text
    assert "-JD" not in caplog.text
    with app.state.session_factory() as db:
        stored = repr(db.execute(select(AnalysisRow)).all()) + repr(
            db.execute(select(AnalysisSkillEvidenceRow)).all()
        )
    assert "-JD" not in stored


def test_get_returns_exactly_what_post_returned(client: TestClient) -> None:
    posted = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    fetched = client.get(f"{API}/analyses/{posted['id']}")

    assert fetched.status_code == 200
    assert fetched.json() == without_tips(posted)


def test_a_pasted_job_description_result_can_be_reloaded_too(client: TestClient) -> None:
    posted = post_job_text(client, JD).json()

    assert client.get(f"{API}/analyses/{posted['id']}").json() == without_tips(posted)


@pytest.mark.parametrize("raw", [str(uuid4()), "not-a-uuid", "../../etc/passwd", "1" * 40])
def test_get_unknown_or_malformed_ids_are_not_found(client: TestClient, raw: str) -> None:
    response = client.get(f"{API}/analyses/{raw}")

    assert response.status_code == 404
    assert set(response.json()) == {"code", "message"}
    assert response.json()["code"] == "not_found"


def test_a_uuid_that_is_not_version_4_is_not_found(client: TestClient) -> None:
    v1 = "6ba7b810-9dad-11d1-80b4-00c04fd430c8"

    assert client.get(f"{API}/analyses/{v1}").json()["code"] == "not_found"


def test_get_after_the_ttl_is_expired(
    timed_client: tuple[TestClient, FastAPI], clock: Clock
) -> None:
    client, _ = timed_client
    posted = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    clock.value += timedelta(hours=23, minutes=59)
    assert client.get(f"{API}/analyses/{posted['id']}").status_code == 200
    clock.value += timedelta(minutes=2)
    response = client.get(f"{API}/analyses/{posted['id']}")

    assert response.status_code == 410
    assert response.json()["code"] == "expired"


def test_expired_results_are_cleaned_up_by_the_next_analysis(
    timed_client: tuple[TestClient, FastAPI], clock: Clock
) -> None:
    client, app = timed_client
    first = post_analysis(client, make_pdf([BACKEND_RESUME])).json()
    clock.value += timedelta(hours=25)

    post_analysis(client, make_pdf([BACKEND_RESUME]))

    assert client.get(f"{API}/analyses/{first['id']}").json()["code"] == "not_found"
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AnalysisRow)) == 1


def test_delete_removes_the_result_and_its_evidence(client: TestClient, app: FastAPI) -> None:
    posted = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    deleted = client.delete(f"{API}/analyses/{posted['id']}")

    assert deleted.status_code == 204
    assert deleted.content == b""
    assert client.get(f"{API}/analyses/{posted['id']}").json()["code"] == "not_found"
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AnalysisSkillEvidenceRow)) == 0
    assert client.delete(f"{API}/analyses/{posted['id']}").status_code == 404


@pytest.mark.parametrize("raw", ["not-a-uuid", str(uuid4())])
def test_delete_unknown_or_malformed_ids_are_not_found(client: TestClient, raw: str) -> None:
    response = client.delete(f"{API}/analyses/{raw}")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_the_skills_list_is_the_taxonomy_for_ui_labels(client: TestClient) -> None:
    response = client.get(f"{API}/skills")

    assert response.status_code == 200
    skills = response.json()
    assert len(skills) >= 150
    assert {"id": "python", "name": "Python", "category": "language"} in skills
    assert all(set(s) == {"id", "name", "category"} for s in skills)


def test_openapi_documents_get_and_delete_by_id(client: TestClient) -> None:
    paths = client.get(f"{API}/openapi.json").json()["paths"]

    assert {"get", "delete"} <= set(paths[f"{API}/analyses/{{analysis_id}}"])
    assert f"{API}/skills" in paths
    assert "204" in paths[f"{API}/analyses/{{analysis_id}}"]["delete"]["responses"]
