"""The skill taxonomy, so the UI can label skills without hard-coding them."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import ServiceDep
from app.schemas.error import ErrorOut
from app.schemas.skill import SkillOut

router = APIRouter(prefix="/skills", tags=["skills"])


@router.get("", response_model=list[SkillOut], responses={503: {"model": ErrorOut}})
def list_skills(service: ServiceDep) -> list[SkillOut]:
    return [SkillOut(id=i, name=n, category=c) for i, n, c in service.list_skills()]
