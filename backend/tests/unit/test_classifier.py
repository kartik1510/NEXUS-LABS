"""Stage 3b: classify each required skill as matched / uncertain / potentially_missing."""

import pytest

from app.ml.catalog import Job, JobSkill
from app.ml.classifier import (
    Evidence,
    SkillResult,
    Status,
    classify,
    keyword_score,
    potential_score,
)
from app.ml.extractor import SkillHit

JOB = Job(
    id="demo",
    title="Demo",
    required=(JobSkill("python", 0.5), JobSkill("sql", 0.3), JobSkill("docker", 0.2)),
)


def hit(skill_id: str, snippet: str, start: int, end: int, snippet_start: int) -> SkillHit:
    return SkillHit(skill_id, start, end, snippet, snippet_start)


def semantic(snippet: str, similarity: float) -> Evidence:
    return Evidence(
        snippet=snippet, start=0, end=len(snippet), method="semantic", similarity=similarity
    )


def test_one_result_per_job_skill_in_job_order() -> None:
    results = classify(JOB, {})

    assert [r.skill_id for r in results] == ["python", "sql", "docker"]
    assert [r.weight for r in results] == [0.5, 0.3, 0.2]


def test_keyword_hit_is_matched_with_snippet_relative_offsets() -> None:
    snippet = "Built APIs with Python daily"
    # The snippet starts at absolute position 100; "Python" sits at 116..122 absolute.
    results = classify(JOB, {"python": hit("python", snippet, 116, 122, 100)})

    python = results[0]
    assert python.status is Status.MATCHED
    assert python.evidence == Evidence(
        snippet=snippet, start=16, end=22, method="keyword", similarity=None
    )
    assert snippet[16:22] == "Python"


def test_semantic_candidate_is_uncertain_with_its_evidence() -> None:
    ev = semantic("Wrote automated checks for every release", 0.81)
    results = classify(JOB, {}, {"docker": ev})

    docker = results[2]
    assert docker.status is Status.UNCERTAIN
    assert docker.evidence == ev
    assert docker.evidence is not None and docker.evidence.method == "semantic"


def test_neither_is_potentially_missing_without_evidence() -> None:
    results = classify(JOB, {})

    assert all(r.status is Status.POTENTIALLY_MISSING for r in results)
    assert all(r.evidence is None for r in results)


def test_keyword_hit_beats_an_uncertain_candidate() -> None:
    results = classify(
        JOB,
        {"sql": hit("sql", "Wrote SQL", 6, 9, 0)},
        {"sql": semantic("something else", 0.9)},
    )

    assert results[1].status is Status.MATCHED
    assert results[1].evidence is not None and results[1].evidence.method == "keyword"


def test_hits_for_skills_outside_the_job_are_ignored() -> None:
    results = classify(JOB, {"cobol": hit("cobol", "COBOL", 0, 5, 0)})

    assert [r.skill_id for r in results] == ["python", "sql", "docker"]
    assert all(r.status is Status.POTENTIALLY_MISSING for r in results)


def test_empty_hits_score_zero_not_an_error() -> None:
    results = classify(JOB, {})

    assert keyword_score(results) == 0.0
    assert potential_score(results) == 0.0


def test_keyword_score_counts_only_matched() -> None:
    results = classify(
        JOB,
        {"python": hit("python", "Python", 0, 6, 0)},
        {"sql": semantic("queries", 0.8)},
    )

    assert keyword_score(results) == pytest.approx(50.0)


def test_potential_score_counts_uncertain_at_half_weight() -> None:
    results = classify(
        JOB,
        {"python": hit("python", "Python", 0, 6, 0)},
        {"sql": semantic("queries", 0.8), "docker": semantic("containers", 0.8)},
    )

    assert potential_score(results) == pytest.approx(50.0 + 0.5 * 30.0 + 0.5 * 20.0)
    assert potential_score(results) >= keyword_score(results)


def test_results_are_immutable() -> None:
    result = SkillResult("python", Status.POTENTIALLY_MISSING, 0.5, None)

    with pytest.raises(AttributeError):
        result.status = Status.MATCHED  # type: ignore[misc]
