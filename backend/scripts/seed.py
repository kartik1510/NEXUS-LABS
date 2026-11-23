"""Bring the database to the latest schema and load the curated data.

Usage (from ``backend/``):  ``python -m scripts.seed``

Safe to run repeatedly: migrations are idempotent and seeding is an upsert.
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import get_settings
from app.db.repositories import seed_catalog
from app.db.session import make_engine, make_session_factory
from app.ml.catalog import load_catalog

BACKEND_DIR = Path(__file__).resolve().parents[1]


def main() -> None:
    settings = get_settings()
    catalog = load_catalog(settings.data_dir)

    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")

    engine = make_engine(settings.database_url)
    with make_session_factory(engine)() as session:
        seed_catalog(session, catalog)
        session.commit()
    print(
        f"Seeded {len(catalog.skills)} skills, {len(catalog.jobs)} roles and "
        f"{len(catalog.resources)} resources (taxonomy {catalog.taxonomy_version})."
    )


if __name__ == "__main__":
    main()
