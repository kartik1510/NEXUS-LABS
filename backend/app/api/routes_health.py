"""Liveness (``/health``) and readiness (``/ready``: database and data files)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text

from app.ml.catalog import Catalog

router = APIRouter(tags=["health"])

DATA_FILES = ("skills.json", "jobs.json", "resources.json")


class HealthOut(BaseModel):
    status: str


class ReadyOut(BaseModel):
    status: str
    checks: dict[str, bool]


@router.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(status="ok")


def _database_ok(request: Request) -> bool:
    try:
        with request.app.state.session_factory() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        return False
    return True


def _data_ok(request: Request) -> bool:
    catalog: Catalog | None = request.app.state.catalog
    data_dir = request.app.state.settings.data_dir
    return catalog is not None and all((data_dir / name).is_file() for name in DATA_FILES)


@router.get("/ready", response_model=ReadyOut, responses={503: {"model": ReadyOut}})
def ready(request: Request) -> JSONResponse:
    checks = {"db": _database_ok(request), "data": _data_ok(request)}
    semantic = request.app.state.semantic
    if semantic is not None:  # absent only when the curated data failed to load
        checks["model"] = semantic.status == "ready"
    ok = all(checks.values())
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ready" if ok else "not_ready", "checks": checks},
    )
