"""Analysis response models. The UI renders exactly these fields and nothing else."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.extras import RoadmapStepOut, TipOut

SkillStatus = Literal["matched", "uncertain", "potentially_missing"]


class EvidenceOut(BaseModel):
    """The resume sentence behind a status. ``start``/``end`` index ``snippet`` in UTF-16 code
    units, so ``snippet.slice(start, end)`` in a browser is exactly the matched text."""

    snippet: str
    start: int
    end: int
    method: Literal["keyword", "semantic"]
    similarity: float | None = None


class SkillResultOut(BaseModel):
    skill_id: str
    name: str
    category: str
    status: SkillStatus
    weight: float
    evidence: EvidenceOut | None = None


class GapOut(BaseModel):
    skill_id: str
    name: str
    weight: float


class ResourceOut(BaseModel):
    id: str
    title: str
    url: str
    level: str
    type: str
    covered_skill_ids: list[str]
    gap_weight: float


class AnalysisSummaryOut(BaseModel):
    """One row of the caller's history. No evidence: a list does not need the snippets."""

    id: UUID
    job_id: str
    job_title: str
    score: float
    potential_score: float | None = None
    matcher_mode: Literal["keyword", "hybrid"]
    created_at: datetime
    expires_at: datetime


class AnalysisOut(BaseModel):
    id: UUID
    job_id: str
    job_title: str
    score: float
    potential_score: float | None = None
    matcher_mode: Literal["keyword", "hybrid"]
    parser_version: str
    taxonomy_version: str
    created_at: datetime
    expires_at: datetime
    skills: list[SkillResultOut]
    gaps: list[GapOut]
    resources: list[ResourceOut]
    # Derived from the stored evidence, so a reload shows exactly what the first response did.
    roadmap: list[RoadmapStepOut] = Field(default_factory=list)
    category_coverage: dict[str, float] = Field(default_factory=dict)


class AnalysisCreatedOut(AnalysisOut):
    """What ``POST /analyses`` returns.

    The tips are here and not in :class:`AnalysisOut` because they need the resume text, which is
    never stored: a later ``GET`` has no text to check and therefore no tips to show.
    """

    tips: list[TipOut] = Field(default_factory=list)
