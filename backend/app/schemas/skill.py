"""Taxonomy entries, for labelling skills in the UI."""

from __future__ import annotations

from pydantic import BaseModel


class SkillOut(BaseModel):
    id: str
    name: str
    category: str
