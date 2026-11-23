"""The resource link checker, exercised against a throwaway local HTTP server."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from scripts.check_links import check_url, check_urls, main


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/ok":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"fine")
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
        elif self.path == "/slow":
            time.sleep(1.5)
            self.send_response(200)
            self.end_headers()
        elif self.path == "/boom":
            self.send_response(500)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *_: object) -> None:  # keep test output quiet
        return


@pytest.fixture(scope="module")
def base() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_a_200_is_ok(base: str) -> None:
    result = check_url(f"{base}/ok")

    assert (result.ok, result.status, result.error) == (True, 200, None)


def test_redirects_are_followed(base: str) -> None:
    assert check_url(f"{base}/redirect").ok is True


@pytest.mark.parametrize(("path", "status"), [("/missing", 404), ("/boom", 500)])
def test_http_errors_are_not_ok(base: str, path: str, status: int) -> None:
    result = check_url(f"{base}{path}")

    assert (result.ok, result.status) == (False, status)


def test_a_timeout_is_reported_not_raised(base: str) -> None:
    result = check_url(f"{base}/slow", timeout=0.3)

    assert result.ok is False
    assert result.status is None
    assert result.error


def test_an_unreachable_host_is_reported_not_raised() -> None:
    result = check_url("http://127.0.0.1:9/nothing", timeout=1.0)

    assert result.ok is False and result.error


def test_check_urls_keeps_the_input_order(base: str) -> None:
    urls = [f"{base}/missing", f"{base}/ok", f"{base}/redirect"]

    results = check_urls(urls, workers=3)

    assert [r.url for r in results] == urls
    assert [r.ok for r in results] == [False, True, True]


def test_main_marks_only_passing_links_as_verified_today(base: str, tmp_path: Path) -> None:
    resources = {
        "resources": [
            {"id": "a", "url": f"{base}/ok", "last_verified_at": "2020-01-01"},
            {"id": "b", "url": f"{base}/missing", "last_verified_at": "2020-01-01"},
        ]
    }
    (tmp_path / "resources.json").write_text(json.dumps(resources), encoding="utf-8")

    code = main(["--data-dir", str(tmp_path), "--update"], today=lambda: date(2026, 11, 23))

    updated = json.loads((tmp_path / "resources.json").read_text(encoding="utf-8"))["resources"]
    assert code == 1  # one link failed
    assert updated[0]["last_verified_at"] == "2026-11-23"
    assert updated[1]["last_verified_at"] == "2020-01-01"  # a failing link is never marked verified


def test_main_exits_zero_when_every_link_works(base: str, tmp_path: Path) -> None:
    resources = {"resources": [{"id": "a", "url": f"{base}/ok", "last_verified_at": "2020-01-01"}]}
    (tmp_path / "resources.json").write_text(json.dumps(resources), encoding="utf-8")

    assert main(["--data-dir", str(tmp_path)], today=lambda: date(2026, 11, 23)) == 0


@pytest.mark.parametrize(
    "url",
    ["file:///etc/passwd", "ftp://example.com/x", "javascript:alert(1)", "data:text/plain,hi", ""],
)
def test_only_http_and_https_urls_are_ever_requested(url: str) -> None:
    result = check_url(url)

    assert result.ok is False
    assert result.status is None
    assert "scheme" in (result.error or "")
