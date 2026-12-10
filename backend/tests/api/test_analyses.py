"""POST /analyses: the happy path and every error code."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.repositories import AnalysisRepository
from app.parsing.resume import MAX_BYTES, MAX_PAGES
from app.services.analysis_service import to_analysis_out
from tests.api.helpers import (
    API,
    BACKEND_RESUME,
    BACKEND_RESUME_SCORE,
    CANARY,
    post_analysis,
    without_tips,
)
from tests.files import PNG_HEADER, make_blank_pdf, make_docx, make_pdf, make_zip_bomb_docx


def test_pdf_happy_path(client: TestClient, app: FastAPI) -> None:
    response = post_analysis(client, make_pdf([BACKEND_RESUME]))

    assert response.status_code == 200
    body = response.json()
    assert body["job_id"] == "junior-backend-engineer"
    assert body["job_title"] == "Junior Backend Engineer"
    assert body["score"] == pytest.approx(BACKEND_RESUME_SCORE)
    assert body["potential_score"] == pytest.approx(BACKEND_RESUME_SCORE)  # nothing uncertain
    assert body["matcher_mode"] == "hybrid"
    assert body["parser_version"] == "1"
    assert body["taxonomy_version"] == app.state.catalog.taxonomy_version
    UUID(body["id"])
    created, expires = (datetime.fromisoformat(body[k]) for k in ("created_at", "expires_at"))
    assert expires - created == timedelta(hours=24)

    by_id = {s["skill_id"]: s for s in body["skills"]}
    assert {k for k, s in by_id.items() if s["status"] == "matched"} == {
        "python", "sql", "postgresql", "git", "rest-apis", "docker", "testing",
    }  # fmt: skip
    assert {k for k, s in by_id.items() if s["status"] == "potentially_missing"} == {
        "linux", "ci-cd", "agile",
    }  # fmt: skip
    assert {g["skill_id"] for g in body["gaps"]} == {"linux", "ci-cd", "agile"}


def test_every_matched_skill_has_evidence_that_points_at_the_keyword(
    client: TestClient, app: FastAPI
) -> None:
    body = post_analysis(client, make_pdf([BACKEND_RESUME])).json()
    catalog = app.state.catalog

    for skill in body["skills"]:
        if skill["status"] == "matched":
            evidence = skill["evidence"]
            skill_def = catalog.skills[skill["skill_id"]]
            forms = {skill_def.name.lower(), *(a.lower() for a in skill_def.aliases)}
            assert evidence["method"] == "keyword" and evidence["similarity"] is None
            assert len(evidence["snippet"]) <= 240
            assert evidence["snippet"][evidence["start"] : evidence["end"]].lower() in forms
        else:
            assert skill["evidence"] is None


def test_skills_are_sorted_by_weight_and_resources_cover_gaps(client: TestClient) -> None:
    body = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    weights = [s["weight"] for s in body["skills"]]
    assert weights == sorted(weights, reverse=True)
    gap_ids = {g["skill_id"] for g in body["gaps"]}
    assert 1 <= len(body["resources"]) <= 5
    for resource in body["resources"]:
        assert resource["url"].startswith("https://")
        assert set(resource["covered_skill_ids"]) <= gap_ids


def test_docx_happy_path(client: TestClient) -> None:
    data = make_docx(BACKEND_RESUME.splitlines())

    response = post_analysis(
        client,
        data,
        filename="resume.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    assert response.status_code == 200
    assert response.json()["score"] == pytest.approx(BACKEND_RESUME_SCORE)


def test_result_is_persisted_and_matches_the_response(client: TestClient, app: FastAPI) -> None:
    body = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    with app.state.session_factory() as db:
        record = AnalysisRepository(db).get(UUID(body["id"]))
    assert record is not None
    assert to_analysis_out(record, app.state.catalog).model_dump(mode="json") == without_tips(body)


@pytest.mark.parametrize(
    "data",
    [make_docx([]), make_pdf(["I enjoy gardening and long walks."])],
    ids=["empty-docx", "no-known-skills"],
)
def test_resume_without_skills_scores_zero(client: TestClient, data: bytes) -> None:
    response = post_analysis(client, data)

    assert response.status_code == 200
    body = response.json()
    assert body["score"] == 0.0
    assert all(
        s["status"] == "potentially_missing" and s["evidence"] is None for s in body["skills"]
    )
    assert 1 <= len(body["resources"]) <= 5


@pytest.mark.parametrize(
    ("make", "job_id", "status", "code"),
    [
        (lambda: PNG_HEADER, "junior-backend-engineer", 415, "unsupported_format"),
        (lambda: b"%PDF-" + b"0" * MAX_BYTES, "junior-backend-engineer", 413, "file_too_large"),
        (lambda: make_zip_bomb_docx(25), "junior-backend-engineer", 413, "file_too_large"),
        (
            lambda: make_pdf([f"Python {CANARY}"] * (MAX_PAGES + 1)),
            "junior-backend-engineer",
            422,
            "too_many_pages",
        ),
        (lambda: make_blank_pdf(1), "junior-backend-engineer", 422, "no_text_layer"),
        (lambda: b"%PDF-1.4\n" + b"garbage" * 40, "junior-backend-engineer", 422, "corrupt_file"),
        (lambda: make_pdf([f"Python {CANARY}"]), "no-such-role", 404, "unknown_job"),
    ],
    ids=[
        "unsupported_format",
        "file_too_large",
        "zip_bomb",
        "too_many_pages",
        "no_text_layer",
        "corrupt_file",
        "unknown_job",
    ],
)
def test_each_error_code_has_the_planned_status_and_a_clean_body(
    client: TestClient,
    make,
    job_id: str,
    status: int,
    code: str,  # type: ignore[no-untyped-def]
) -> None:
    response = post_analysis(client, make(), job_id=job_id)

    assert response.status_code == status
    body = response.json()
    assert set(body) == {"code", "message"}
    assert body["code"] == code
    assert CANARY not in response.text


@pytest.mark.parametrize(
    "filename",
    [
        "../../etc/passwd",
        "..\\..\\windows\\win32.ini",
        "a\x00b.pdf",
        "x" * 600 + ".pdf",
        "r" + chr(0xE9) + "sum" + chr(0xE9) + ".pdf",
    ],
    ids=["unix-traversal", "windows-traversal", "nul-byte", "very-long", "unicode"],
)
def test_hostile_filenames_are_ignored(client: TestClient, filename: str) -> None:
    response = post_analysis(client, make_pdf([BACKEND_RESUME]), filename=filename)

    assert response.status_code == 200
    assert response.json()["score"] == pytest.approx(BACKEND_RESUME_SCORE)


def test_a_part_without_a_filename_is_not_a_file_upload(client: TestClient) -> None:
    # Browsers send an empty filename when no file was chosen; Starlette treats that part as a
    # plain form field, so the required "resume" file is missing.
    response = post_analysis(client, make_pdf([BACKEND_RESUME]), filename="")

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_content_decides_the_format_not_the_name_or_content_type(client: TestClient) -> None:
    pdf_named_docx = post_analysis(
        client, make_pdf([BACKEND_RESUME]), filename="resume.docx", content_type="text/plain"
    )
    text_named_pdf = post_analysis(client, b"just some text", filename="resume.pdf")

    assert pdf_named_docx.status_code == 200
    assert text_named_pdf.status_code == 415


def test_missing_fields_are_invalid_requests_without_echoing_input(client: TestClient) -> None:
    no_file = client.post(f"{API}/analyses", data={"job_id": "junior-backend-engineer"})
    no_job = client.post(
        f"{API}/analyses", files={"resume": ("r.pdf", make_pdf([CANARY]), "application/pdf")}
    )

    for response in (no_file, no_job):
        assert response.status_code == 422
        assert set(response.json()) == {"code", "message"}
        assert response.json()["code"] == "invalid_request"
        assert CANARY not in response.text


def test_oversized_body_is_rejected_by_content_length(client: TestClient) -> None:
    response = client.post(
        f"{API}/analyses",
        content=b"x" * (MAX_BYTES + 2 * 1024 * 1024),
        headers={"content-type": "multipart/form-data; boundary=zzz"},
    )

    assert response.status_code == 413
    assert response.json()["code"] == "file_too_large"


def test_oversized_streamed_body_without_content_length_is_rejected(client: TestClient) -> None:
    def chunks():  # type: ignore[no-untyped-def]
        for _ in range(14):
            yield b"x" * (1024 * 1024)

    response = client.post(
        f"{API}/analyses",
        content=chunks(),
        headers={"content-type": "multipart/form-data; boundary=zzz"},
    )

    assert response.status_code == 413
    assert response.json()["code"] == "file_too_large"


def test_openapi_documents_the_error_schema_for_every_failure(client: TestClient) -> None:
    spec = client.get(f"{API}/openapi.json").json()

    responses = spec["paths"][f"{API}/analyses"]["post"]["responses"]
    for status in ("200", "404", "413", "415", "422", "503"):
        assert status in responses, status
    for status in ("404", "413", "415", "422", "503"):
        assert responses[status]["content"]["application/json"]["schema"]["$ref"].endswith(
            "ErrorOut"
        )
    assert "AnalysisOut" in spec["components"]["schemas"]
