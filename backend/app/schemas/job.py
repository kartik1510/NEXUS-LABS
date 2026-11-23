"""Role (job) response models."""

from __future__ import annotations

from pydantic import BaseModel


class JobSummaryOut(BaseModel):
    id: str
    title: str
    skill_count: int


class RequiredSkillOut(BaseModel):
    skill_id: str
    name: str
    category: str
    weight: float


class JobDetailOut(BaseModel):
    id: str
    title: str
    required: list[RequiredSkillOut]
