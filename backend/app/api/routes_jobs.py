"""Roles the user can analyse a resume against."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CatalogDep
from app.core.errors import AppError
from app.schemas.error import ErrorOut
from app.schemas.job import JobDetailOut, JobSummaryOut, RequiredSkillOut

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=list[JobSummaryOut], responses={503: {"model": ErrorOut}})
def list_jobs(catalog: CatalogDep) -> list[JobSummaryOut]:
    return [
        JobSummaryOut(id=job.id, title=job.title, skill_count=len(job.required))
        for job in catalog.jobs.values()
    ]


@router.get(
    "/{job_id}",
    response_model=JobDetailOut,
    responses={404: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def get_job(job_id: str, catalog: CatalogDep) -> JobDetailOut:
    job = catalog.jobs.get(job_id)
    if job is None:
        raise AppError("unknown_job")
    return JobDetailOut(
        id=job.id,
        title=job.title,
        required=[
            RequiredSkillOut(
                skill_id=r.skill_id,
                name=catalog.skills[r.skill_id].name,
                category=catalog.skills[r.skill_id].category,
                weight=r.weight,
            )
            for r in job.required
        ],
    )
