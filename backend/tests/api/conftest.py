"""API test fixtures: a fresh in-memory app per test, seeded from the real data/ directory."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings(data_dir: Path) -> Settings:
    return Settings(_env_file=None, database_url="sqlite://", data_dir=data_dir)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def auth_settings(data_dir: Path) -> Settings:
    return Settings(
        _env_file=None,
        database_url="sqlite://",
        data_dir=data_dir,
        enable_auth=True,
        password_iterations=1_000,  # the real default is far higher; the tests only need speed
    )


@pytest.fixture
def auth_client(auth_settings: Settings) -> Iterator[TestClient]:
    app = create_app(auth_settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
