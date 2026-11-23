"""Stage 3a: weighted coverage score.

    S = 100 * sum(w_i * m_i) / sum(w_i)        m_i in {0, 1}, clamped to 0..100

Called "coverage", never "match probability": it is a weighted share of required skills for
which the resume contains a keyword, nothing more. Pure functions, no I/O.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

UNCERTAIN_CREDIT = 0.5
_DECIMALS = 6


def validate_weights(weights: Mapping[str, float]) -> None:
    """Raise ``ValueError`` for negative, non-finite or zero-sum weights."""
    for skill_id, weight in weights.items():
        if isinstance(weight, bool) or not math.isfinite(weight):
            raise ValueError(f"weight for '{skill_id}' must be a finite number, got {weight!r}")
        if weight < 0:
            raise ValueError(f"weight for '{skill_id}' must not be negative, got {weight!r}")
    if math.fsum(weights.values()) <= 0:
        raise ValueError("weights must have a positive sum (zero-sum weights are rejected)")


def _coverage(weights: Mapping[str, float], credit: Mapping[str, float]) -> float:
    validate_weights(weights)
    total = math.fsum(weights.values())
    earned = math.fsum(weight * credit.get(skill_id, 0.0) for skill_id, weight in weights.items())
    return round(max(0.0, min(100.0, 100.0 * earned / total)), _DECIMALS)


def coverage_score(weights: Mapping[str, float], matched: Iterable[str]) -> float:
    """Weighted coverage 0-100 of the required skills in ``weights`` that were matched."""
    return _coverage(weights, dict.fromkeys(matched, 1.0))


def potential_coverage(
    weights: Mapping[str, float], matched: Iterable[str], uncertain: Iterable[str]
) -> float:
    """Like :func:`coverage_score` but uncertain skills count at half weight (an estimate)."""
    credit = dict.fromkeys(uncertain, UNCERTAIN_CREDIT)
    credit.update(dict.fromkeys(matched, 1.0))  # a keyword match always beats "uncertain"
    return _coverage(weights, credit)
