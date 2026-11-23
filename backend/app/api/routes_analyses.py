"""Analyses. Routes only: parsing, scoring and storage live in the service."""

from __future__ import annotations

import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.api.deps import ServiceDep, UserDep
from app.core.errors import AppError
from app.parsing.resume import MAX_BYTES
from app.schemas.analysis import AnalysisCreatedOut, AnalysisOut, AnalysisSummaryOut
from app.schemas.error import ErrorOut
from app.schemas.extras import RoleRankOut, WhatIfOut
from app.services.analysis_service import MAX_JOB_TEXT_CHARS
from app.services.auth_service import UserRecord
from app.services.pdf_export import build_pdf


def _owner(user: UserRecord | None) -> UUID | None:
    """The id of the signed-in user, or None when accounts are off."""
    return user.id if user else None


def _no_store(response: Response) -> None:
    """Resume evidence must never sit in a browser, proxy or shared cache."""
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/analyses", tags=["analyses"], dependencies=[Depends(_no_store)])

ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    404: {"model": ErrorOut, "description": "unknown_job"},
    413: {"model": ErrorOut, "description": "file_too_large"},
    415: {"model": ErrorOut, "description": "unsupported_format"},
    422: {
        "model": ErrorOut,
        "description": "too_many_pages, no_text_layer, corrupt_file or invalid_request",
    },
    503: {"model": ErrorOut, "description": "model_unavailable or not_ready"},
}


@router.post("", response_model=AnalysisCreatedOut, responses=ERROR_RESPONSES)
async def create_analysis(
    resume: Annotated[UploadFile, File()],
    service: ServiceDep,
    user: UserDep,
    job_id: Annotated[str | None, Form(min_length=1, max_length=64)] = None,
    job_text: Annotated[str | None, Form(max_length=MAX_JOB_TEXT_CHARS)] = None,
) -> AnalysisCreatedOut:
    # Read at most one byte past the limit: the parser then rejects it as file_too_large.
    # The uploaded filename and content type are deliberately never looked at.
    data = await resume.read(MAX_BYTES + 1)
    return await run_in_threadpool(service.analyze, data, job_id, job_text, _owner(user))


@router.get(
    "",
    response_model=list[AnalysisSummaryOut],
    responses={401: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def list_analyses(service: ServiceDep, user: UserDep) -> list[AnalysisSummaryOut]:
    """The caller's own results, newest first.

    History needs accounts, so this always answers ``unauthorized`` when they are off.
    """
    if user is None:
        raise AppError("unauthorized")
    return service.history(user.id)


@router.post("/rank-roles", response_model=list[RoleRankOut], responses=ERROR_RESPONSES)
async def rank_roles(
    resume: Annotated[UploadFile, File()],
    service: ServiceDep,
    user: UserDep,  # unused, but resolving it makes this route need a session when accounts are on
) -> list[RoleRankOut]:
    """How well each curated role fits this resume, best first.

    A preview: the resume is read once and nothing is stored. It reads an uploaded resume like
    analysing one does, so with accounts on it needs the same session.
    """
    data = await resume.read(MAX_BYTES + 1)
    return await run_in_threadpool(service.rank_roles, data)


# The one spelling the API ever emits: lowercase, hyphenated, version 4 (variant 8, 9, a or b).
_CANONICAL_ID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", re.ASCII
)


def _analysis_id(raw: str) -> UUID:
    """Accept only the canonical spelling of a version-4 UUID; anything else is simply not found
    (never a 422 echo). ``UUID()`` alone also takes upper case, braces, ``urn:uuid:`` and no
    hyphens, so one analysis would have many URLs, and caches and logs would key on all of them."""
    if not _CANONICAL_ID.fullmatch(raw):
        raise AppError("not_found")
    return UUID(raw)


@router.get(
    "/{analysis_id}",
    response_model=AnalysisOut,
    responses={404: {"model": ErrorOut}, 410: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def get_analysis(analysis_id: str, service: ServiceDep, user: UserDep) -> AnalysisOut:
    return service.get(_analysis_id(analysis_id), owner=_owner(user))


@router.delete(
    "/{analysis_id}",
    status_code=204,
    responses={404: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def delete_analysis(analysis_id: str, service: ServiceDep, user: UserDep) -> Response:
    service.delete(_analysis_id(analysis_id), owner=_owner(user))
    return Response(status_code=204)


@router.get(
    "/{analysis_id}/what-if",
    response_model=WhatIfOut,
    responses={404: {"model": ErrorOut}, 422: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def what_if(
    analysis_id: str,
    add: Annotated[str, Query(min_length=1, max_length=64)],
    service: ServiceDep,
    user: UserDep,
) -> WhatIfOut:
    """The coverage this analysis would have if one more skill were matched."""
    return service.what_if(_analysis_id(analysis_id), add, owner=_owner(user))


@router.get(
    "/{analysis_id}/pdf",
    response_class=Response,
    responses={404: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def download_pdf(analysis_id: str, service: ServiceDep, user: UserDep) -> Response:
    """The result as a PDF, for sending to a mentor.

    It holds exactly what the API returns: the score, the per-skill evidence and the resource
    links. Nothing else, because there is nothing else to hold.
    """
    analysis = service.get(_analysis_id(analysis_id), owner=_owner(user))
    return Response(
        content=build_pdf(analysis),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="skillbridge-{analysis.id}.pdf"',
            # Set here, not by the router dependency: a route that returns a Response of its own
            # discards the injected one, so the dependency's header would be lost.
            "Cache-Control": "no-store",
        },
    )
