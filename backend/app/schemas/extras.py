"""Response models for the actionable extras: roadmap, tips, what-if and role ranking."""

from __future__ import annotations

from pydantic import BaseModel


class RoadmapStepOut(BaseModel):
    """One step of the learning roadmap. ``required`` says whether the role asks for this skill;
    a prerequisite the role does not ask for is still listed, but it is not a gap in itself."""

    skill_id: str
    name: str
    weight: float
    required: bool


class TipOut(BaseModel):
    """One piece of advice about the resume itself."""

    code: str
    message: str


class WhatIfOut(BaseModel):
    """The coverage before and after one more skill is matched."""

    added_skill_id: str
    before: float
    after: float
    delta: float


class RoleRankOut(BaseModel):
    """How well a role fits the resume, best first."""

    job_id: str
    title: str
    score: float
