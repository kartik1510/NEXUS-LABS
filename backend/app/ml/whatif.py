"""Stage 5a: the what-if simulator.

One question, one number: "what would the coverage be if this one skill were matched?". It is a
pure function over the same results the score is computed from, so the "before" it reports is the
number the result already shows. Pure functions, no I/O.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.ml.catalog import Catalog
from app.ml.classifier import SkillResult, Status
from app.ml.scorer import coverage_score


class UnknownSkill(ValueError):
    """The skill id is not in the taxonomy at all, so it cannot be simulated."""


@dataclass(frozen=True)
class WhatIf:
    """``before`` is the stored score; ``after`` treats ``added_skill_id`` as matched."""

    added_skill_id: str
    before: float
    after: float
    delta: float


def what_if(results: Sequence[SkillResult], add: str, catalog: Catalog) -> WhatIf:
    """The score if ``add`` were matched.

    A skill the role does not ask for cannot be matched: it carries no weight in the total, so it
    changes nothing. A skill that is already matched changes nothing either. Only a gap moves the
    number, and it moves it by exactly that skill's weight.
    """
    if add not in catalog.skills:
        raise UnknownSkill(add)

    weights = {r.skill_id: r.weight for r in results}
    matched = {r.skill_id for r in results if r.status is Status.MATCHED}
    before = coverage_score(weights, matched) if weights else 0.0

    if add in weights:
        after = coverage_score(weights, matched | {add})
    else:
        after = before

    return WhatIf(
        added_skill_id=add,
        before=before,
        after=after,
        delta=round(after - before, 6),
    )
