"""The API reads uploaded files only through the sandboxed parser."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app
from app.parsing.resume import ParsedResume
from app.parsing.sandbox import ParserSandbox
from tests.api.helpers import API, BACKEND_RESUME, post_analysis
from tests.files import make_pdf, make_pdf_inflate_bomb


def test_uploads_go_through_the_parser_the_app_was_given(settings: Settings) -> None:
    seen: list[bytes] = []

    def spy(data: bytes) -> ParsedResume:
        seen.append(data)
        return ParsedResume(text="Skills: Python", page_count=1, kind="pdf")

    pdf = make_pdf(["this text is never read: the spy answers"])
    with TestClient(create_app(settings, parser=spy), raise_server_exceptions=False) as client:
        body = post_analysis(client, pdf).json()

    assert seen == [pdf]
    assert {s["skill_id"]: s["status"] for s in body["skills"]}["python"] == "matched"


def test_by_default_the_app_uses_a_sandbox_with_the_configured_limits(data_dir: Path) -> None:
    settings = Settings(
        _env_file=None,
        database_url="sqlite://",
        data_dir=data_dir,
        parser_memory_limit_mb=640,
        parser_timeout_seconds=12.5,
    )

    app = create_app(settings)

    sandbox = app.state.service._parse.__self__
    assert isinstance(sandbox, ParserSandbox)
    assert sandbox.memory_limit_mb == 640
    assert sandbox.timeout_seconds == 12.5
    assert sandbox.pid is None or isinstance(sandbox.pid, int)


def test_a_decompression_bomb_is_a_clean_422_and_the_api_keeps_working(settings: Settings) -> None:
    sandbox = ParserSandbox(memory_limit_mb=300, timeout_seconds=60.0)
    bomb = make_pdf_inflate_bomb(inflated_mb=600)
    try:
        with TestClient(
            create_app(settings, parser=sandbox.parse), raise_server_exceptions=False
        ) as client:
            refused = post_analysis(client, bomb)
            next_one = post_analysis(client, make_pdf([BACKEND_RESUME]))
            health = client.get(f"{API}/health")
    finally:
        sandbox.close()

    assert refused.status_code == 422
    assert refused.json()["code"] == "corrupt_file"
    assert next_one.status_code == 200
    assert health.status_code == 200


def test_the_memory_limit_has_a_floor_that_a_real_parse_fits_in(data_dir: Path) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, data_dir=data_dir, parser_memory_limit_mb=64)
