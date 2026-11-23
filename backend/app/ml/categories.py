"""Stage 5c: weighted coverage per skill category.

The headline score mixes every skill together. This splits it up, so the UI can show that a
candidate covers most of the role's languages but none of its infrastructure.

Like the score, the coverage is weighted: a category the role gives 60% of its weight to counts
more than one it gives 5% to. Pure functions, no I/O.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.ml.catalog import Catalog
from app.ml.classifier import SkillResult, Status

_DECIMALS = 6


def category_coverage(results: Sequence[SkillResult], catalog: Catalog) -> dict[str, float]:
    """Coverage per category, 0..100.

    Only the categories the role actually asks for are reported; a category with no required
    skill is absent rather than zero, because there was nothing to miss.
    """
    totals: dict[str, float] = {}
    earned: dict[str, float] = {}

    for result in results:
        skill = catalog.skills.get(result.skill_id)
        if skill is None:
            continue
        totals[skill.category] = totals.get(skill.category, 0.0) + result.weight
        if result.status is Status.MATCHED:
            earned[skill.category] = earned.get(skill.category, 0.0) + result.weight

    coverage: dict[str, float] = {}
    for category, total in totals.items():
        if total <= 0:
            coverage[category] = 0.0
            continue
        coverage[category] = round(100.0 * earned.get(category, 0.0) / total, _DECIMALS)
    return dict(sorted(coverage.items()))
