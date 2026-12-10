"""Application factory. ``create_app`` wires settings, database, catalog and routes."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import datetime
from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.middleware import BodySizeLimitMiddleware, SafeErrorMiddleware
from app.api.routes_analyses import router as analyses_router
from app.api.routes_auth import router as auth_router
from app.api.routes_health import router as health_router
from app.api.routes_jobs import router as jobs_router
from app.api.routes_skills import router as skills_router
from app.core.config import Settings, get_settings
from app.core.errors import AppError, ModelUnavailable
from app.core.logging import configure_logging
from app.db.repositories import AnalysisRepository, seed_catalog
from app.db.session import ensure_schema, make_engine, make_session_factory
from app.ml.catalog import Catalog, CatalogError, load_catalog
from app.ml.extractor import SkillMatcher
from app.parsing.resume import MAX_BYTES, ParsedResume
from app.parsing.sandbox import shared_sandbox
from app.services.analysis_service import (
    AnalysisService,
    SemanticMatcher,
    UnavailableTier,
    utcnow,
)
from app.services.auth_service import AuthService

API_PREFIX = "/api/v1"
# The 10 MB file limit plus room for multipart framing and the small form fields.
MAX_REQUEST_BYTES = MAX_BYTES + 1024 * 1024

logger = logging.getLogger("nexuslabs.app")


def _error_response(error: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code, content={"code": error.code, "message": error.message}
    )


async def _handle_app_error(_: Request, exc: Exception) -> JSONResponse:
    return _error_response(cast(AppError, exc))


async def _handle_validation_error(_: Request, __: Exception) -> JSONResponse:
    # FastAPI's default body echoes the submitted input, which could include resume content.
    return _error_response(AppError("invalid_request"))


async def _handle_http_exception(_: Request, exc: Exception) -> JSONResponse:
    status_code = cast(StarletteHTTPException, exc).status_code
    if status_code == 404:
        return _error_response(AppError("not_found", "That page does not exist."))
    if status_code == 413:
        return _error_response(AppError("file_too_large"))
    return _error_response(AppError("invalid_request", status_code=status_code))


def _warm_in_background(tier: SemanticMatcher) -> None:
    try:
        tier.warm()
    except ModelUnavailable:
        logger.error(
            "the semantic model could not be loaded; analyses will return model_unavailable"
        )


def _semantic_tier(
    settings: Settings, catalog: Catalog, override: SemanticMatcher | None
) -> SemanticMatcher:
    """The semantic tier every analysis runs. ``override`` is for tests and scripts."""
    if override is not None:
        return override
    try:
        from app.services.semantic_tier import build_semantic_tier
    except ImportError:  # a broken install: fail each analysis rather than skip the tier
        logger.error(
            "the semantic packages are missing (run `uv sync`); analyses will return "
            "model_unavailable"
        )
        return UnavailableTier()
    tier = build_semantic_tier(catalog, settings)
    threading.Thread(target=_warm_in_background, args=(tier,), daemon=True).start()
    return tier


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
    now: Callable[[], datetime] = utcnow,
    semantic: SemanticMatcher | None = None,
    parser: Callable[[bytes], ParsedResume] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="NEXUS LABS",
        version="0.1.0",
        description="Explainable resume-to-role skill-gap analysis.",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
    )

    engine = engine or make_engine(settings.database_url)
    ensure_schema(engine)
    session_factory = make_session_factory(engine)
    try:
        catalog = load_catalog(settings.data_dir)
        catalog_error = None
    except CatalogError as exc:
        catalog, catalog_error = None, str(exc)
        logger.error("curated data could not be loaded: %s", catalog_error)

    service: AnalysisService | None = None
    tier: SemanticMatcher | None = None
    auth: AuthService | None = None
    if settings.enable_auth:
        # Accounts are off by default. When they are on, a result belongs to the person who
        # made it, and the service checks that on every read, write and delete.
        auth = AuthService(
            session_factory,
            password_iterations=settings.password_iterations,
            session_ttl_hours=settings.session_ttl_hours,
            now=now,
        )
    if catalog is not None:
        with session_factory() as db:
            seed_catalog(db, catalog)
            AnalysisRepository(db).delete_expired(now())
            db.commit()
        tier = _semantic_tier(settings, catalog, semantic)
        service = AnalysisService(
            catalog,
            SkillMatcher(catalog.skills.values()),
            session_factory,
            settings,
            tier,
            now=now,
            auth=auth,
            # Uploaded files are untrusted: parse them in a worker with a memory limit and a
            # deadline (see app/parsing/sandbox.py). The worker starts when the first file needs it.
            parser=parser
            or shared_sandbox(
                settings.parser_memory_limit_mb, settings.parser_timeout_seconds
            ).parse,
        )

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.catalog = catalog
    app.state.catalog_error = catalog_error
    app.state.service = service
    app.state.semantic = tier
    app.state.auth = auth

    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)

    # Added innermost-first: the last one added is outermost, so CORS headers reach error bodies.
    app.add_middleware(BodySizeLimitMiddleware, max_body_bytes=MAX_REQUEST_BYTES)
    app.add_middleware(SafeErrorMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "DELETE"],
        # Authorization carries the session token once someone signs in (Accounts, ENABLE_AUTH).
        allow_headers=["Content-Type", "Authorization"],
        allow_credentials=False,
    )

    app.include_router(health_router, prefix=API_PREFIX)
    app.include_router(jobs_router, prefix=API_PREFIX)
    app.include_router(skills_router, prefix=API_PREFIX)
    app.include_router(analyses_router, prefix=API_PREFIX)
    app.include_router(auth_router, prefix=API_PREFIX)
    return app


def _default_app() -> FastAPI:
    return create_app()


# ``uvicorn app.main:app`` builds the real app lazily on first attribute access.
def __getattr__(name: str) -> FastAPI:
    if name == "app":
        application = _default_app()
        globals()["app"] = application
        return application
    raise AttributeError(name)
