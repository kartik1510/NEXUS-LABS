"""Precision/recall/F1 and bootstrap confidence intervals over per-case (tp, fp, fn) counts."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
from numpy.typing import NDArray

Counts = tuple[int, int, int]  # true positives, false positives, false negatives
METRICS = ("precision", "recall", "f1")


def micro_prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    """Micro-averaged precision, recall and F1; a zero denominator gives 0.0, never an error."""
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def _prf(totals: NDArray[np.float64]) -> NDArray[np.float64]:
    """Vectorised :func:`micro_prf` over rows of (tp, fp, fn); returns rows of (p, r, f1)."""
    tp, fp, fn = totals[:, 0], totals[:, 1], totals[:, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        precision = np.where(tp + fp > 0, tp / (tp + fp), 0.0)
        recall = np.where(tp + fn > 0, tp / (tp + fn), 0.0)
        f1 = np.where(precision + recall > 0, 2 * precision * recall / (precision + recall), 0.0)
    return np.stack([precision, recall, f1], axis=1)


def _resampled_totals(
    per_case: NDArray[np.float64], indices: NDArray[np.int64]
) -> NDArray[np.float64]:
    totals: NDArray[np.float64] = per_case[indices].sum(axis=1)  # (resamples, 3)
    return totals


def _percentile_bounds(values: NDArray[np.float64], alpha: float) -> tuple[float, float]:
    low, high = np.percentile(values, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(low), float(high)


def _indices(n_cases: int, n: int, seed: int) -> NDArray[np.int64]:
    return np.random.default_rng(seed).integers(0, n_cases, size=(n, n_cases))


def bootstrap_ci(
    per_case: Sequence[Counts], *, n: int = 2000, seed: int = 7, alpha: float = 0.05
) -> dict[str, tuple[float, float]]:
    """Percentile bootstrap over *cases*: resample whole resumes with replacement ``n`` times."""
    data = np.array(per_case, dtype=np.float64).reshape(len(per_case), 3)
    scores = _prf(_resampled_totals(data, _indices(len(data), n, seed)))
    return {name: _percentile_bounds(scores[:, i], alpha) for i, name in enumerate(METRICS)}


def paired_bootstrap_diff(
    a: Sequence[Counts], b: Sequence[Counts], *, n: int = 2000, seed: int = 7, alpha: float = 0.05
) -> dict[str, tuple[float, float]]:
    """Interval for ``metric(b) - metric(a)``, resampling the same cases for both tiers."""
    if len(a) != len(b):
        raise ValueError("both tiers must be scored on the same cases")
    first = np.array(a, dtype=np.float64).reshape(len(a), 3)
    second = np.array(b, dtype=np.float64).reshape(len(b), 3)
    indices = _indices(len(first), n, seed)
    difference = _prf(_resampled_totals(second, indices)) - _prf(_resampled_totals(first, indices))
    return {name: _percentile_bounds(difference[:, i], alpha) for i, name in enumerate(METRICS)}


def choose_threshold(f1_by_threshold: Mapping[float, float]) -> float:
    """The threshold with the best F1; ties go to the higher (more cautious) threshold."""
    if not f1_by_threshold:
        raise ValueError("no thresholds to choose from")
    return max(f1_by_threshold.items(), key=lambda item: (round(item[1], 12), item[0]))[0]
