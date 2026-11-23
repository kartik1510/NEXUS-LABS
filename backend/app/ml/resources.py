"""Stage 5: recommend learning resources for the gap skills.

Resources are ranked by the total role weight of the gap skills they cover, so the first one
the user sees fixes the biggest gap. Ties break by title, then id, so output is deterministic.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.ml.catalog import Resource

_DECIMALS = 9  # absorbs float noise so 0.1 + 0.2 ties with 0.3


@dataclass(frozen=True)
class Recommendation:
    resource_id: str
    covered_skill_ids: tuple[str, ...]
    gap_weight: float


def recommend(
    gaps: Mapping[str, float], resources: Sequence[Resource], limit: int = 5
) -> list[Recommendation]:
    """Top ``limit`` resources by gap weight covered; ``gaps`` maps skill id to role weight."""
    scored: list[tuple[Resource, Recommendation]] = []
    for resource in resources:
        covered = [skill_id for skill_id in dict.fromkeys(resource.skills) if skill_id in gaps]
        if not covered:
            continue
        covered.sort(key=lambda skill_id: (-gaps[skill_id], skill_id))
        total = round(math.fsum(gaps[skill_id] for skill_id in covered), _DECIMALS)
        scored.append((resource, Recommendation(resource.id, tuple(covered), total)))
    scored.sort(key=lambda pair: (-pair[1].gap_weight, pair[0].title, pair[0].id))
    return [recommendation for _, recommendation in scored[: max(limit, 0)]]
