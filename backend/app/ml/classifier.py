"""Stage 3b: classify every required skill and keep the evidence behind each status.

Every number the UI shows must trace to evidence, so a ``SkillResult`` carries the snippet
(and the offsets of the match *within that snippet*) or nothing at all. The raw resume text
is never needed again after this stage. Pure functions, no I/O.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from app.ml.catalog import Job
from app.ml.extractor import SkillHit
from app.ml.scorer import coverage_score, potential_coverage


class Status(StrEnum):
    MATCHED = "matched"
    UNCERTAIN = "uncertain"
    POTENTIALLY_MISSING = "potentially_missing"


@dataclass(frozen=True)
class Evidence:
    """The resume sentence that backs a status. ``start``/``end`` index the *snippet*."""

    snippet: str
    start: int
    end: int
    method: Literal["keyword", "semantic"]
    similarity: float | None


@dataclass(frozen=True)
class SkillResult:
    skill_id: str
    status: Status
    weight: float
    evidence: Evidence | None


def _keyword_evidence(hit: SkillHit) -> Evidence:
    return Evidence(
        snippet=hit.snippet,
        start=hit.start - hit.snippet_start,
        end=hit.end - hit.snippet_start,
        method="keyword",
        similarity=None,
    )


def classify(
    job: Job,
    hits: Mapping[str, SkillHit],
    uncertain: Mapping[str, Evidence] | None = None,
) -> list[SkillResult]:
    """One result per required skill, in the job's order."""
    uncertain = uncertain or {}
    results: list[SkillResult] = []
    for required in job.required:
        skill_id = required.skill_id
        if skill_id in hits:
            results.append(
                SkillResult(
                    skill_id, Status.MATCHED, required.weight, _keyword_evidence(hits[skill_id])
                )
            )
        elif skill_id in uncertain:
            results.append(
                SkillResult(skill_id, Status.UNCERTAIN, required.weight, uncertain[skill_id])
            )
        else:
            results.append(SkillResult(skill_id, Status.POTENTIALLY_MISSING, required.weight, None))
    return results


def _weights(results: Sequence[SkillResult]) -> dict[str, float]:
    return {r.skill_id: r.weight for r in results}


def _ids(results: Sequence[SkillResult], status: Status) -> list[str]:
    return [r.skill_id for r in results if r.status is status]


def keyword_score(results: Sequence[SkillResult]) -> float:
    """Headline coverage: only keyword-matched skills count."""
    return coverage_score(_weights(results), _ids(results, Status.MATCHED))


def potential_score(results: Sequence[SkillResult]) -> float:
    """Estimate: matched at full weight, uncertain at half weight."""
    return potential_coverage(
        _weights(results), _ids(results, Status.MATCHED), _ids(results, Status.UNCERTAIN)
    )
