"""Engine and session helpers (SQLite for local runs and tests, PostgreSQL 16 in Compose)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base

_MEMORY_URLS = {"sqlite://", "sqlite:///:memory:"}
_BACKEND_DIR = Path(__file__).resolve().parents[2]


def normalise_url(url: str) -> str:
    """Use the installed psycopg 3 driver for plain ``postgresql://`` URLs."""
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    return url


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def make_engine(url: str) -> Engine:
    url = normalise_url(url)
    if url.startswith("sqlite"):
        options: dict[str, Any] = {"connect_args": {"check_same_thread": False}}
        if url in _MEMORY_URLS:
            options["poolclass"] = StaticPool  # one shared connection keeps the in-memory DB
        engine = create_engine(url, **options)
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
        return engine
    return create_engine(url, pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def create_all_for_tests(engine: Engine) -> None:
    """Create the schema straight from the models (tests; real runs use Alembic)."""
    from app.db import models  # noqa: F401  (registers the tables on Base.metadata)

    Base.metadata.create_all(engine)


def ensure_schema(engine: Engine) -> None:
    """Bring the schema up to date: straight from the models for an in-memory SQLite database
    (tests), otherwise by running the Alembic migrations."""
    url = engine.url
    if url.get_backend_name() == "sqlite" and url.database in (None, "", ":memory:"):
        create_all_for_tests(engine)
        return
    config = Config(str(_BACKEND_DIR / "alembic.ini"))
    rendered = url.render_as_string(hide_password=False).replace("%", "%%")
    config.set_main_option("sqlalchemy.url", rendered)
    command.upgrade(config, "head")
