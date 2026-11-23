"""The API boundary: offsets the browser can use, no caching of resume text, canonical ids,
and expired results that are really deleted.

Astral characters are built with ``chr`` so the source holds no invisible or exotic text.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.db.models import AnalysisRow
from app.db.repositories import AnalysisRecord, EvidenceRecord
from app.main import create_app
from app.ml.catalog import load_catalog
from app.services.analysis_service import to_analysis_out
from tests.api.helpers import API, BACKEND_RESUME, post_analysis
from tests.files import make_docx, make_pdf

EMOJI = chr(0x1F600)  # one code point, two UTF-16 code units
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def utf16_slice(text: str, start: int, end: int) -> str:
    """What ``text.slice(start, end)`` returns in JavaScript, where indexes count UTF-16 units."""
    units = text.encode("utf-16-le")
    return units[start * 2 : end * 2].decode("utf-16-le")


def post_docx(client: TestClient, paragraphs: list[str]):  # type: ignore[no-untyped-def]
    return post_analysis(client, make_docx(paragraphs), filename="r.docx", content_type=DOCX_TYPE)


def python_evidence(body: dict) -> dict:  # type: ignore[type-arg]
    return next(s for s in body["skills"] if s["skill_id"] == "python")["evidence"]


# --- evidence offsets are UTF-16 code units, because the browser slices strings that way -----


def test_keyword_offsets_count_utf16_units_after_an_emoji(client: TestClient) -> None:
    line = f"Built {EMOJI}{EMOJI} services in Python every day."
    posted = post_docx(client, [line]).json()

    evidence = python_evidence(posted)

    assert evidence["snippet"].count(EMOJI) == 2
    assert utf16_slice(evidence["snippet"], evidence["start"], evidence["end"]) == "Python"
    # The test only means something if code-point offsets would have been wrong here.
    assert evidence["snippet"][evidence["start"] : evidence["end"]] != "Python"


def test_a_reload_reports_the_same_utf16_offsets(client: TestClient) -> None:
    posted = post_docx(client, [f"{EMOJI} Wrote Python tools."]).json()

    reloaded = client.get(f"{API}/analyses/{posted['id']}").json()

    evidence = python_evidence(reloaded)
    assert utf16_slice(evidence["snippet"], evidence["start"], evidence["end"]) == "Python"
    assert evidence == python_evidence(posted)


def test_semantic_offsets_are_converted_too(data_dir: Path) -> None:
    catalog = load_catalog(data_dir)
    snippet = f"{EMOJI}{EMOJI} used pythonic scripts"
    now = datetime(2026, 11, 23, tzinfo=UTC)
    record = AnalysisRecord(
        id=uuid4(),
        job_id="junior-backend-engineer",
        score=10.0,
        potential_score=20.0,
        matcher_mode="hybrid",
        parser_version="test",
        taxonomy_version=catalog.taxonomy_version,
        created_at=now,
        expires_at=now + timedelta(hours=1),
        evidence=(
            EvidenceRecord(
                skill_id="python",
                status="uncertain",
                weight=0.2,
                snippet=snippet,
                start=0,
                end=len(snippet),
                method="semantic",
                similarity=0.8,
            ),
        ),
    )

    evidence = to_analysis_out(record, catalog).skills[0].evidence

    assert evidence is not None
    assert evidence.start == 0
    assert evidence.end == len(snippet) + 2  # each emoji is one code point but two UTF-16 units
    assert utf16_slice(evidence.snippet, evidence.start, evidence.end) == snippet


# --- resume text must not sit in a browser or proxy cache -------------------------------------


def test_analysis_responses_are_not_cacheable(client: TestClient) -> None:
    posted = post_analysis(client, make_pdf([BACKEND_RESUME]))
    reloaded = client.get(f"{API}/analyses/{posted.json()['id']}")

    assert posted.headers["cache-control"] == "no-store"
    assert reloaded.headers["cache-control"] == "no-store"


# --- ids: one canonical spelling -------------------------------------------------------------


def non_canonical_spellings(value: UUID) -> list[str]:
    return [str(value).upper(), value.hex, f"{{{value}}}", f"urn:uuid:{value}", f" {value}"]


def test_only_the_canonical_lowercase_spelling_of_an_id_is_found(client: TestClient) -> None:
    posted = post_analysis(client, make_pdf([BACKEND_RESUME])).json()
    analysis_id = UUID(posted["id"])

    assert client.get(f"{API}/analyses/{analysis_id}").status_code == 200
    for spelling in non_canonical_spellings(analysis_id):
        response = client.get(f"{API}/analyses/{spelling}")
        assert response.status_code == 404, spelling
        assert response.json()["code"] == "not_found"
        assert client.delete(f"{API}/analyses/{spelling}").status_code == 404, spelling
    assert client.get(f"{API}/analyses/{analysis_id}").status_code == 200  # nothing was deleted


# --- an expired result is deleted when it is asked for ---------------------------------------


class Clock:
    def __init__(self) -> None:
        self.value = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.value


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def timed(data_dir: Path, clock: Clock) -> Iterator[tuple[TestClient, FastAPI]]:
    settings = Settings(
        _env_file=None, database_url="sqlite://", data_dir=data_dir, resume_ttl_hours=24
    )
    app = create_app(settings, now=clock)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, app


def test_asking_for_an_expired_result_deletes_it(
    timed: tuple[TestClient, FastAPI], clock: Clock
) -> None:
    client, app = timed
    posted = post_analysis(client, make_pdf([BACKEND_RESUME])).json()
    clock.value += timedelta(hours=25)

    first = client.get(f"{API}/analyses/{posted['id']}")
    with app.state.session_factory() as db:
        remaining = db.scalar(select(func.count()).select_from(AnalysisRow))
    second = client.get(f"{API}/analyses/{posted['id']}")

    assert first.status_code == 410
    assert first.json()["code"] == "expired"
    assert remaining == 0, "the expired row and its evidence snippets must be gone"
    assert second.status_code == 404


# --- the text cap applies to what is analysed, not to what was uploaded -----------------------

LIGATURE = chr(0xFDFA)  # normalisation turns this one character into eighteen


def python_status(body: dict) -> str:  # type: ignore[type-arg]
    return next(s for s in body["skills"] if s["skill_id"] == "python")["status"]


def test_text_that_normalising_grew_past_the_cap_is_not_analysed(client: TestClient) -> None:
    body = post_docx(client, [LIGATURE * 30_000, "Python"]).json()  # 540,000 characters once folded

    assert python_status(body) == "potentially_missing"


def test_the_same_resume_without_the_blow_up_is_analysed(client: TestClient) -> None:
    body = post_docx(client, [LIGATURE * 1_000, "Python"]).json()

    assert python_status(body) == "matched"


def test_ranking_roles_applies_the_same_cap(client: TestClient) -> None:
    response = client.post(
        f"{API}/analyses/rank-roles",
        files={"resume": ("r.docx", make_docx([LIGATURE * 30_000, "Python"]), DOCX_TYPE)},
    )

    assert response.status_code == 200
    assert {row["score"] for row in response.json()} == {0.0}
