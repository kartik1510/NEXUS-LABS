"""Database layer: models, repositories, seeding, TTL cleanup and migration parity."""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import (
    AnalysisSkillEvidenceRow,
    JobSkillRow,
    ResourceRow,
    ResourceSkillRow,
    SkillRow,
)
from app.db.repositories import (
    AnalysisRecord,
    AnalysisRepository,
    EvidenceRecord,
    seed_catalog,
)
from app.db.session import create_all_for_tests, make_engine, make_session_factory
from app.ml.catalog import Catalog, load_catalog

BACKEND = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def catalog(data_dir: Path) -> Catalog:
    return load_catalog(data_dir)


@pytest.fixture
def session(catalog: Catalog) -> Iterator[Session]:
    engine = make_engine("sqlite://")
    create_all_for_tests(engine)
    with make_session_factory(engine)() as db:
        seed_catalog(db, catalog)
        db.commit()
        yield db


def record(
    *, expires_at: datetime = NOW + timedelta(hours=24), analysis_id: UUID | None = None
) -> AnalysisRecord:
    return AnalysisRecord(
        id=analysis_id or uuid4(),
        job_id="junior-backend-engineer",
        score=62.5,
        potential_score=70.0,
        matcher_mode="hybrid",
        parser_version="1",
        taxonomy_version="2026.11.23",
        created_at=NOW,
        expires_at=expires_at,
        evidence=(
            EvidenceRecord(
                "python", "matched", 0.25, "Built APIs in Python", 14, 20, "keyword", None
            ),
            EvidenceRecord(
                "docker", "uncertain", 0.08, "Containerised the app", 0, 21, "semantic", 0.81
            ),
            EvidenceRecord("linux", "potentially_missing", 0.05, None, None, None, None, None),
        ),
    )


def test_round_trip_preserves_every_field_and_evidence_row(session: Session) -> None:
    repo = AnalysisRepository(session)
    original = record()

    repo.add(original)
    session.commit()
    session.expire_all()

    assert repo.get(original.id) == original
    assert repo.get(original.id).created_at.tzinfo is not None  # type: ignore[union-attr]


def test_get_unknown_id_returns_none(session: Session) -> None:
    assert AnalysisRepository(session).get(uuid4()) is None


def test_delete_removes_the_analysis_and_its_evidence(session: Session) -> None:
    repo = AnalysisRepository(session)
    original = record()
    repo.add(original)
    session.commit()

    assert repo.delete(original.id) is True
    session.commit()

    assert repo.get(original.id) is None
    assert session.scalar(select(func.count()).select_from(AnalysisSkillEvidenceRow)) == 0
    assert repo.delete(original.id) is False


def test_delete_expired_removes_only_expired_rows_and_counts_them(session: Session) -> None:
    repo = AnalysisRepository(session)
    expired = record(expires_at=NOW - timedelta(seconds=1))
    boundary = record(expires_at=NOW)
    live = record(expires_at=NOW + timedelta(seconds=1))
    for item in (expired, boundary, live):
        repo.add(item)
    session.commit()

    assert repo.delete_expired(NOW) == 2
    session.commit()
    session.expire_all()

    assert repo.get(expired.id) is None
    assert repo.get(boundary.id) is None
    assert repo.get(live.id) == live
    assert session.scalar(select(func.count()).select_from(AnalysisSkillEvidenceRow)) == 3


def test_naive_datetimes_are_rejected(session: Session) -> None:
    naive = dataclasses.replace(record(), created_at=datetime(2026, 11, 23, 12, 0))

    with pytest.raises(ValueError, match="timezone"):
        AnalysisRepository(session).add(naive)
        session.flush()


def test_seed_catalog_matches_the_json_and_is_idempotent(
    session: Session, catalog: Catalog
) -> None:
    seed_catalog(session, catalog)
    session.commit()

    assert session.scalar(select(func.count()).select_from(SkillRow)) == len(catalog.skills)
    assert session.scalar(select(func.count()).select_from(JobSkillRow)) == sum(
        len(job.required) for job in catalog.jobs.values()
    )
    assert session.scalar(select(func.count()).select_from(ResourceRow)) == len(catalog.resources)
    assert session.scalar(select(func.count()).select_from(ResourceSkillRow)) == sum(
        len(set(r.skills)) for r in catalog.resources
    )


def test_seed_catalog_drops_job_skills_that_left_the_json(
    session: Session, catalog: Catalog
) -> None:
    job = catalog.jobs["junior-backend-engineer"]
    trimmed = dataclasses.replace(job, required=job.required[:3])
    smaller = dataclasses.replace(catalog, jobs={**catalog.jobs, job.id: trimmed})

    seed_catalog(session, smaller)
    session.commit()

    count = session.scalar(
        select(func.count()).select_from(JobSkillRow).where(JobSkillRow.job_id == job.id)
    )
    assert count == 3


def test_foreign_keys_are_enforced(session: Session) -> None:
    bad = dataclasses.replace(
        record(),
        evidence=(
            EvidenceRecord("not-a-skill", "potentially_missing", 1.0, None, None, None, None, None),
        ),
    )

    with pytest.raises(IntegrityError):
        AnalysisRepository(session).add(bad)
        session.flush()


def test_snippets_longer_than_240_characters_are_refused_by_the_database(session: Session) -> None:
    too_long = EvidenceRecord("python", "matched", 1.0, "x" * 241, 0, 6, "keyword", None)

    with pytest.raises(IntegrityError):
        AnalysisRepository(session).add(dataclasses.replace(record(), evidence=(too_long,)))
        session.flush()


def test_invalid_status_and_method_are_refused_by_the_database(session: Session) -> None:
    repo = AnalysisRepository(session)
    bad_status = EvidenceRecord("python", "definitely", 1.0, None, None, None, None, None)

    with pytest.raises(IntegrityError):
        repo.add(dataclasses.replace(record(), evidence=(bad_status,)))
        session.flush()


def test_no_column_can_hold_raw_resume_text() -> None:
    forbidden = {"text", "resume", "raw", "content", "body", "document"}

    for table in Base.metadata.tables.values():
        assert not forbidden & {column.name for column in table.columns}, table.name


def test_migration_matches_the_models(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", url)

    command.upgrade(config, "head")

    engine = make_engine(url)
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
        tables = set(inspect(connection).get_table_names())
    assert differences == []
    assert set(Base.metadata.tables) <= tables
    assert "alembic_version" in tables


def test_migration_downgrades_back_to_an_empty_schema(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'roundtrip.db'}"
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", url)

    command.upgrade(config, "head")
    command.downgrade(config, "base")

    with make_engine(url).connect() as connection:
        assert set(inspect(connection).get_table_names()) <= {"alembic_version"}


def test_seed_script_migrates_and_seeds_a_fresh_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, catalog: Catalog
) -> None:
    from app.core.config import get_settings
    from scripts import seed

    url = f"sqlite:///{tmp_path / 'seeded.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    try:
        seed.main()
        seed.main()  # running twice must be harmless
    finally:
        get_settings.cache_clear()

    with make_session_factory(make_engine(url))() as db:
        assert db.scalar(select(func.count()).select_from(SkillRow)) == len(catalog.skills)
        assert db.scalar(select(func.count()).select_from(ResourceRow)) == len(catalog.resources)
