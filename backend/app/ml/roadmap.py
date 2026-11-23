"""Stage 5b: the learning roadmap.

The gaps of a result in the order they should be learned. The base order is the gap weight,
largest first, but an unmet prerequisite is moved in front of the skill that needs it: SQL
before PostgreSQL. Each skill appears once.

The roadmap is built from the stored evidence rows only, so it is the same on the response that
created the analysis and on a later reload of it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.ml.catalog import Catalog
from app.ml.classifier import SkillResult, Status


@dataclass(frozen=True)
class RoadmapStep:
    """One step. ``required`` says whether the role asks for this skill; a prerequisite that the
    role does not ask for is still worth learning first, but it is not a gap in itself."""

    skill_id: str
    name: str
    weight: float
    required: bool


def build_roadmap(results: Sequence[SkillResult], catalog: Catalog) -> list[RoadmapStep]:
    """The learning order for the gaps in ``results``."""
    by_id = {r.skill_id: r for r in results}
    gaps = sorted(
        (r for r in results if r.status is Status.POTENTIALLY_MISSING),
        key=lambda r: (-r.weight, r.skill_id),
    )

    steps: list[RoadmapStep] = []
    seen: set[str] = set()

    def emit(skill_id: str) -> None:
        # Marked before recursing, so a cycle in the taxonomy cannot loop forever.
        if skill_id in seen:
            return
        seen.add(skill_id)
        skill = catalog.skills.get(skill_id)
        if skill is None:
            return
        for prerequisite in skill.prerequisites:
            known = by_id.get(prerequisite)
            if known is not None and known.status is Status.MATCHED:
                continue  # already in the resume: nothing to learn first
            emit(prerequisite)
        steps.append(_step(skill_id, by_id, catalog))

    for gap in gaps:
        emit(gap.skill_id)
    return steps


def _step(skill_id: str, by_id: dict[str, SkillResult], catalog: Catalog) -> RoadmapStep:
    skill = catalog.skills.get(skill_id)
    result = by_id.get(skill_id)
    return RoadmapStep(
        skill_id=skill_id,
        name=skill.name if skill else skill_id,
        weight=result.weight if result else 0.0,
        required=result is not None,
    )
