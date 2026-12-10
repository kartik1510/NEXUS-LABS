"""The semantic tier: uncertain skills, the separate potential score, and the 503 when it fails.

A planted encoder stands in for the model, so these tests are exact and need no download.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from numpy.typing import NDArray
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.errors import ModelUnavailable
from app.db.models import AnalysisRow
from app.main import create_app
from app.ml.catalog import Catalog, load_catalog
from app.ml.semantic import skill_text
from app.services.semantic_tier import SemanticTier
from tests.api.helpers import API, CANARY, post_analysis, without_tips
from tests.files import make_pdf

DIM = 256
PACKAGING = "Packaged the service so it runs the same on every laptop."
RESUME = f"""Jane Doe - Backend developer
Skills: Python, SQL, PostgreSQL, Git
Built REST APIs and wrote unit tests for every endpoint.
{PACKAGING}
Hobbies: bird watching and chess {CANARY}
"""


class PlantedEncoder:
    """Each known skill text gets its own basis vector; a few chosen sentences are planted
    near a skill; everything else is the zero vector (similarity 0 to everything)."""

    def __init__(self, catalog: Catalog, planted: dict[str, tuple[str, float]]) -> None:
        self.skill_index = {skill_text(s): i for i, s in enumerate(catalog.skills.values())}
        self.skill_ids = {s.id: i for i, s in enumerate(catalog.skills.values())}
        self.planted = planted  # sentence -> (skill id, cosine to that skill)
        self.calls = 0

    def encode(self, texts: Sequence[str]) -> NDArray[np.float32]:
        self.calls += 1
        rows = np.zeros((len(texts), DIM), dtype=np.float32)
        for row, text in enumerate(texts):
            if text in self.skill_index:
                rows[row, self.skill_index[text]] = 1.0
            elif text in self.planted:
                skill_id, cosine = self.planted[text]
                rows[row, self.skill_ids[skill_id]] = cosine
                rows[row, DIM - 1] = float(np.sqrt(1 - cosine**2))
        return rows


class BrokenEncoder:
    def encode(self, texts: Sequence[str]) -> NDArray[np.float32]:
        raise ModelUnavailable("model could not be loaded")


@pytest.fixture(scope="module")
def catalog(data_dir: Path) -> Catalog:
    return load_catalog(data_dir)


def hybrid_settings(data_dir: Path, tmp_path: Path, threshold: float = 0.75) -> Settings:
    return Settings(
        _env_file=None,
        database_url="sqlite://",
        data_dir=data_dir,
        semantic_threshold=threshold,
    )


def make_tier(
    catalog: Catalog, encoder: object, tmp_path: Path, threshold: float = 0.75
) -> SemanticTier:
    return SemanticTier(encoder, catalog.skills, tmp_path / "cache", "stub-model", threshold)  # type: ignore[arg-type]


@pytest.fixture
def hybrid(
    data_dir: Path, catalog: Catalog, tmp_path: Path
) -> Iterator[tuple[TestClient, FastAPI, PlantedEncoder]]:
    encoder = PlantedEncoder(catalog, {PACKAGING: ("docker", 0.9)})
    tier = make_tier(catalog, encoder, tmp_path)
    tier.warm()
    app = create_app(hybrid_settings(data_dir, tmp_path), semantic=tier)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, app, encoder


def test_hybrid_adds_uncertain_skills_with_semantic_evidence_and_a_potential_score(
    hybrid: tuple[TestClient, FastAPI, PlantedEncoder],
) -> None:
    client, _, _ = hybrid

    body = post_analysis(client, make_pdf([RESUME])).json()

    assert body["matcher_mode"] == "hybrid"
    docker = next(s for s in body["skills"] if s["skill_id"] == "docker")
    assert docker["status"] == "uncertain"
    assert docker["evidence"]["method"] == "semantic"
    assert docker["evidence"]["snippet"] == PACKAGING
    assert docker["evidence"]["similarity"] == pytest.approx(0.9, abs=1e-3)
    # Docker weighs 0.08 for this role: the potential score adds half of it (4 points).
    assert body["potential_score"] == pytest.approx(body["score"] + 4.0)


def test_uncertain_skills_never_change_the_headline_score(
    hybrid: tuple[TestClient, FastAPI, PlantedEncoder], client: TestClient
) -> None:
    hybrid_client, _, _ = hybrid

    nothing_found = post_analysis(client, make_pdf([RESUME])).json()
    mixed = post_analysis(hybrid_client, make_pdf([RESUME])).json()

    assert mixed["score"] == pytest.approx(nothing_found["score"])
    assert nothing_found["potential_score"] == pytest.approx(nothing_found["score"])
    assert mixed["potential_score"] > mixed["score"]


def test_a_keyword_match_is_never_replaced_by_a_semantic_guess(
    hybrid: tuple[TestClient, FastAPI, PlantedEncoder],
) -> None:
    client, _, _ = hybrid

    body = post_analysis(client, make_pdf([RESUME])).json()

    python = next(s for s in body["skills"] if s["skill_id"] == "python")
    assert python["status"] == "matched" and python["evidence"]["method"] == "keyword"


def test_unrelated_resume_text_is_never_returned_as_evidence(
    hybrid: tuple[TestClient, FastAPI, PlantedEncoder],
) -> None:
    client, _, _ = hybrid

    response = post_analysis(client, make_pdf([RESUME]))

    assert CANARY not in response.text
    assert "bird watching" not in response.text


def test_hybrid_results_reload_exactly(hybrid: tuple[TestClient, FastAPI, PlantedEncoder]) -> None:
    client, _, _ = hybrid
    posted = post_analysis(client, make_pdf([RESUME])).json()

    assert client.get(f"{API}/analyses/{posted['id']}").json() == without_tips(posted)


def test_a_failing_model_is_a_503_and_never_a_silent_keyword_result(
    data_dir: Path, catalog: Catalog, tmp_path: Path
) -> None:
    app = create_app(
        hybrid_settings(data_dir, tmp_path), semantic=make_tier(catalog, BrokenEncoder(), tmp_path)
    )
    with TestClient(app, raise_server_exceptions=False) as client:
        response = post_analysis(client, make_pdf([RESUME]))

        assert response.status_code == 503
        assert response.json()["code"] == "model_unavailable"
        assert set(response.json()) == {"code", "message"}
        assert CANARY not in response.text
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AnalysisRow)) == 0


def test_semantic_analysis_always_runs_even_when_keyword_mode_is_asked_for(
    data_dir: Path, catalog: Catalog, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MATCHER_MODE", "keyword")  # left over in an old .env file
    encoder = PlantedEncoder(catalog, {PACKAGING: ("docker", 0.9)})
    settings = Settings(
        _env_file=None, database_url="sqlite://", data_dir=data_dir, semantic_threshold=0.75
    )
    app = create_app(settings, semantic=make_tier(catalog, encoder, tmp_path))

    with TestClient(app, raise_server_exceptions=False) as client:
        body = post_analysis(client, make_pdf([RESUME])).json()

    docker = next(s for s in body["skills"] if s["skill_id"] == "docker")
    assert docker["status"] == "uncertain"
    assert body["matcher_mode"] == "hybrid"
    assert body["potential_score"] > body["score"]


def test_ready_always_reports_the_model(
    hybrid: tuple[TestClient, FastAPI, PlantedEncoder],
) -> None:
    client, _, _ = hybrid

    assert client.get(f"{API}/ready").json() == {
        "status": "ready",
        "checks": {"db": True, "data": True, "model": True},
    }


def test_ready_is_503_while_the_model_has_not_loaded(
    data_dir: Path, catalog: Catalog, tmp_path: Path
) -> None:
    app = create_app(
        hybrid_settings(data_dir, tmp_path), semantic=make_tier(catalog, BrokenEncoder(), tmp_path)
    )

    with TestClient(app, raise_server_exceptions=False) as client:
        not_warmed = client.get(f"{API}/ready")
        client.post(
            f"{API}/analyses",
            files={"resume": ("r.pdf", make_pdf([RESUME]), "application/pdf")},
            data={"job_id": "junior-backend-engineer"},
        )
        after_failure = client.get(f"{API}/ready")

    assert not_warmed.status_code == 503
    assert not_warmed.json()["checks"]["model"] is False
    assert after_failure.json()["checks"]["model"] is False


def test_without_the_semantic_dependencies_every_analysis_is_model_unavailable(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import builtins

    real_import = builtins.__import__

    def refuse(name: str, *args: object, **kwargs: object) -> object:
        if name == "app.services.semantic_tier":
            raise ImportError("numpy is not installed")
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(builtins, "__import__", refuse)
    settings = Settings(_env_file=None, database_url="sqlite://", data_dir=data_dir)
    app = create_app(settings)
    monkeypatch.undo()

    with TestClient(app, raise_server_exceptions=False) as client:
        response = post_analysis(client, make_pdf([RESUME]))

    assert response.status_code == 503
    assert response.json()["code"] == "model_unavailable"
