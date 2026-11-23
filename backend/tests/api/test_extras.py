"""The actionable extras: what-if, rank-roles, the roadmap, the tips and the category chart."""

from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.models import AnalysisRow
from tests.api.helpers import API, BACKEND_RESUME, post_analysis
from tests.files import PNG_HEADER, make_pdf

FRONTEND_RESUME = "Jane Doe\nBuilt web apps with JavaScript and React."


def test_the_result_carries_a_roadmap_and_the_category_coverage(client: TestClient) -> None:
    body = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    assert [step["skill_id"] for step in body["roadmap"]] == ["agile", "ci-cd", "linux"]
    assert body["category_coverage"] == {
        "data": 100.0,
        "devops": 44.444444,
        "language": 100.0,
        "practices": 77.272727,
        "web": 100.0,
    }


def test_the_roadmap_puts_a_prerequisite_before_the_skill_that_needs_it(
    client: TestClient,
) -> None:
    # CSS carries more weight than HTML, but HTML is what you learn first.
    body = post_analysis(client, make_pdf([FRONTEND_RESUME]), job_id="frontend-developer").json()

    roadmap = [step["skill_id"] for step in body["roadmap"]]
    assert roadmap.index("html") < roadmap.index("css")


def test_a_roadmap_step_says_whether_the_role_asks_for_it(client: TestClient) -> None:
    body = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    steps = {step["skill_id"]: step for step in body["roadmap"]}
    assert steps["linux"]["required"] is True
    assert steps["linux"]["weight"] > 0
    assert steps["linux"]["name"]


def test_tips_are_returned_when_the_result_is_created(client: TestClient) -> None:
    body = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    assert {tip["code"] for tip in body["tips"]} == {"too_short", "missing_contact"}
    for tip in body["tips"]:
        assert tip["message"]


def test_tips_are_not_returned_when_the_result_is_reloaded(client: TestClient) -> None:
    # The resume text is never stored, so a reload has no tips to show.
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    fetched = client.get(f"{API}/analyses/{created['id']}").json()

    assert "tips" not in fetched


def test_a_reload_returns_the_same_roadmap_and_category_coverage(client: TestClient) -> None:
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    fetched = client.get(f"{API}/analyses/{created['id']}").json()

    assert fetched["roadmap"] == created["roadmap"]
    assert fetched["category_coverage"] == created["category_coverage"]


def test_what_if_reports_the_score_with_one_more_skill(client: TestClient) -> None:
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    response = client.get(f"{API}/analyses/{created['id']}/what-if", params={"add": "linux"})

    assert response.status_code == 200
    assert response.json() == {
        "added_skill_id": "linux",
        "before": 85.0,
        "after": 90.0,
        "delta": 5.0,
    }


def test_what_if_with_a_skill_the_role_does_not_ask_for_changes_nothing(
    client: TestClient,
) -> None:
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    response = client.get(f"{API}/analyses/{created['id']}/what-if", params={"add": "kubernetes"})

    assert response.status_code == 200
    assert response.json()["delta"] == 0.0


def test_what_if_on_an_unknown_analysis_is_not_found(client: TestClient) -> None:
    response = client.get(f"{API}/analyses/{uuid4()}/what-if", params={"add": "linux"})

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_what_if_with_an_unknown_skill_is_not_found(client: TestClient) -> None:
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    response = client.get(f"{API}/analyses/{created['id']}/what-if", params={"add": "cobol"})

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_what_if_without_a_skill_is_an_invalid_request(client: TestClient) -> None:
    created = post_analysis(client, make_pdf([BACKEND_RESUME])).json()

    response = client.get(f"{API}/analyses/{created['id']}/what-if")

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_rank_roles_lists_every_role_best_first(client: TestClient, app: FastAPI) -> None:
    response = client.post(
        f"{API}/analyses/rank-roles",
        files={"resume": ("r.pdf", make_pdf([BACKEND_RESUME]), "application/pdf")},
    )

    assert response.status_code == 200
    body = response.json()
    assert {row["job_id"] for row in body} == set(app.state.catalog.jobs)
    assert body == sorted(body, key=lambda row: (-row["score"], row["title"]))
    assert body[0]["job_id"] == "junior-backend-engineer"
    assert body[0]["score"] == 85.0


def test_rank_roles_stores_nothing(client: TestClient, app: FastAPI) -> None:
    # It is a preview of the roles, not a result.
    response = client.post(
        f"{API}/analyses/rank-roles",
        files={"resume": ("r.pdf", make_pdf([BACKEND_RESUME]), "application/pdf")},
    )

    assert response.status_code == 200
    with app.state.session_factory() as db:
        assert db.query(AnalysisRow).count() == 0


def test_rank_roles_rejects_a_file_it_cannot_read(client: TestClient) -> None:
    response = client.post(
        f"{API}/analyses/rank-roles",
        files={"resume": ("r.png", PNG_HEADER, "image/png")},
    )

    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_format"


def test_the_extras_are_documented_in_the_openapi_document(client: TestClient) -> None:
    spec = client.get(f"{API}/openapi.json").json()

    assert f"{API}/analyses/rank-roles" in spec["paths"]
    assert f"{API}/analyses/{{analysis_id}}/what-if" in spec["paths"]
    for name in ("WhatIfOut", "RoleRankOut", "RoadmapStepOut", "TipOut"):
        assert name in spec["components"]["schemas"]
