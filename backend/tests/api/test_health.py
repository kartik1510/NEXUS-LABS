"""Liveness, readiness and the shape of transport-level errors."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.api.helpers import API


def test_health(client: TestClient) -> None:
    response = client.get(f"{API}/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_reports_db_and_data(client: TestClient) -> None:
    response = client.get(f"{API}/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"db": True, "data": True, "model": True},
    }


def test_not_ready_when_the_data_directory_is_empty(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, database_url="sqlite://", data_dir=tmp_path)
    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        ready = client.get(f"{API}/ready")
        jobs = client.get(f"{API}/jobs")
        health = client.get(f"{API}/health")

    assert ready.status_code == 503
    assert ready.json() == {"status": "not_ready", "checks": {"db": True, "data": False}}
    assert jobs.status_code == 503
    assert set(jobs.json()) == {"code", "message"}
    assert jobs.json()["code"] == "not_ready"
    assert health.status_code == 200  # liveness does not depend on the data


def test_unknown_route_uses_the_error_shape(client: TestClient) -> None:
    response = client.get(f"{API}/no-such-route")

    assert response.status_code == 404
    assert set(response.json()) == {"code", "message"}
    assert response.json()["code"] == "not_found"


def test_wrong_method_uses_the_error_shape(client: TestClient) -> None:
    response = client.put(f"{API}/health")

    assert response.status_code == 405
    assert set(response.json()) == {"code", "message"}
    assert response.json()["code"] == "invalid_request"


def test_cors_allows_only_the_configured_origins(client: TestClient) -> None:
    allowed = client.options(
        f"{API}/analyses",
        headers={"Origin": "http://127.0.0.1:3000", "Access-Control-Request-Method": "POST"},
    )
    denied = client.options(
        f"{API}/analyses",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )

    assert allowed.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"
    assert "access-control-allow-origin" not in denied.headers
