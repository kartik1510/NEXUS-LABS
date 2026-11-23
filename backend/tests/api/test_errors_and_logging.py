"""Privacy: resume text must not reach logs, error bodies, the database or the response."""

from __future__ import annotations

import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.base import Base
from tests.api.helpers import BACKEND_RESUME, CANARY, post_analysis
from tests.files import make_blank_pdf, make_pdf


def test_resume_text_never_reaches_the_logs(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    ok = post_analysis(client, make_pdf([BACKEND_RESUME]))
    bad = post_analysis(client, make_pdf([f"{CANARY} " * 3] * 41))
    blank = post_analysis(client, make_blank_pdf(1))

    assert (ok.status_code, bad.status_code, blank.status_code) == (200, 422, 422)
    assert CANARY not in caplog.text
    assert all(CANARY not in repr(record.__dict__) for record in caplog.records)


def test_only_snippets_that_back_a_result_are_returned_or_stored(
    client: TestClient, app: FastAPI
) -> None:
    response = post_analysis(client, make_pdf([BACKEND_RESUME]))

    assert CANARY not in response.text
    assert "bird watching" not in response.text
    with app.state.session_factory() as db:
        for table in Base.metadata.tables.values():
            for row in db.execute(select(table)).all():
                assert CANARY not in repr(row)
                assert "bird watching" not in repr(row)


def test_unexpected_failures_return_a_generic_body_and_log_only_the_type(
    client: TestClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def boom(*_: object, **__: object) -> None:
        raise RuntimeError(f"parser blew up on {CANARY}")

    monkeypatch.setattr(app.state.service, "analyze", boom)
    caplog.set_level(logging.DEBUG)

    response = post_analysis(client, make_pdf([BACKEND_RESUME]))

    assert response.status_code == 500
    assert set(response.json()) == {"code", "message"}
    assert response.json()["code"] == "internal_error"
    assert CANARY not in response.text
    assert CANARY not in caplog.text
    assert "RuntimeError" in caplog.text
