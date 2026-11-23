"""Stage 5: rank learning resources by the total weight of the gap skills they cover."""

from datetime import date

import pytest

from app.ml.catalog import Resource
from app.ml.resources import Recommendation, recommend


def res(resource_id: str, title: str, skills: list[str]) -> Resource:
    return Resource(
        id=resource_id,
        title=title,
        url=f"https://example.org/{resource_id}",
        skills=tuple(skills),
        level="beginner",
        type="docs",
        last_verified_at=date(2026, 11, 23),
    )


GAPS = {"sql": 0.30, "docker": 0.20, "git": 0.10}


def test_ranks_by_total_gap_weight_descending() -> None:
    resources = [res("r1", "Git book", ["git"]), res("r2", "SQL and Docker", ["sql", "docker"])]

    recs = recommend(GAPS, resources)

    assert [r.resource_id for r in recs] == ["r2", "r1"]
    assert recs[0].gap_weight == pytest.approx(0.50)
    assert recs[0].covered_skill_ids == ("sql", "docker")


def test_ties_are_broken_by_title() -> None:
    resources = [res("r1", "Zebra docker", ["docker"]), res("r2", "Alpha docker", ["docker"])]

    recs = recommend(GAPS, resources)

    assert [r.resource_id for r in recs] == ["r2", "r1"]


def test_limit_is_respected_and_defaults_to_five() -> None:
    resources = [res(f"r{i}", f"Title {i:02d}", ["sql"]) for i in range(9)]

    assert len(recommend(GAPS, resources)) == 5
    assert len(recommend(GAPS, resources, limit=2)) == 2
    assert recommend(GAPS, resources, limit=0) == []


def test_resources_covering_no_gap_are_excluded() -> None:
    resources = [res("r1", "Python intro", ["python"]), res("r2", "Git book", ["git"])]

    recs = recommend(GAPS, resources)

    assert [r.resource_id for r in recs] == ["r2"]


def test_only_gap_skills_count_towards_a_mixed_resource() -> None:
    recs = recommend(GAPS, [res("r1", "Mixed", ["python", "sql", "linux"])])

    assert recs == [Recommendation("r1", ("sql",), pytest.approx(0.30))]  # type: ignore[arg-type]


def test_duplicate_skills_in_a_resource_count_once() -> None:
    recs = recommend(GAPS, [res("r1", "Dup", ["sql", "sql"])])

    assert recs[0].gap_weight == pytest.approx(0.30)
    assert recs[0].covered_skill_ids == ("sql",)


def test_empty_gaps_give_no_recommendations() -> None:
    assert recommend({}, [res("r1", "Anything", ["sql"])]) == []


def test_float_noise_does_not_break_ties() -> None:
    gaps = {"a": 0.1, "b": 0.2, "c": 0.3}
    resources = [res("r1", "Z", ["a", "b"]), res("r2", "A", ["c"])]  # 0.1+0.2 vs 0.3

    assert [r.resource_id for r in recommend(gaps, resources)] == ["r2", "r1"]
