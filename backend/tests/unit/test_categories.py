"""Weighted coverage per skill category."""

import pytest

from app.ml.catalog import Catalog, Skill
from app.ml.categories import category_coverage
from app.ml.classifier import SkillResult, Status


def skill(skill_id: str, category: str) -> Skill:
    return Skill(
        id=skill_id,
        name=skill_id.title(),
        category=category,
        aliases=(),
        description="A skill",
    )


def catalog(*skills: Skill) -> Catalog:
    return Catalog(
        skills={s.id: s for s in skills},
        jobs={},
        resources=(),
        taxonomy_version="test",
    )


def result(skill_id: str, status: Status, weight: float) -> SkillResult:
    return SkillResult(skill_id, status, weight, None)


CATALOG = catalog(
    skill("python", "language"),
    skill("sql", "data"),
    skill("pandas", "data"),
    skill("docker", "devops"),
)


def test_coverage_is_the_weighted_share_matched_in_each_category() -> None:
    results = [
        result("python", Status.MATCHED, 0.4),
        result("sql", Status.MATCHED, 0.2),
        result("pandas", Status.POTENTIALLY_MISSING, 0.2),
        result("docker", Status.POTENTIALLY_MISSING, 0.2),
    ]

    coverage = category_coverage(results, CATALOG)

    assert coverage["language"] == pytest.approx(100.0)
    assert coverage["data"] == pytest.approx(50.0)  # sql matched, pandas not
    assert coverage["devops"] == pytest.approx(0.0)


def test_an_uncertain_skill_does_not_count_as_matched() -> None:
    results = [
        result("python", Status.MATCHED, 0.5),
        result("sql", Status.UNCERTAIN, 0.5),
    ]

    coverage = category_coverage(results, CATALOG)

    assert coverage["data"] == pytest.approx(0.0)


def test_a_category_the_role_does_not_ask_for_is_absent() -> None:
    results = [result("python", Status.MATCHED, 1.0)]

    coverage = category_coverage(results, CATALOG)

    assert set(coverage) == {"language"}


def test_the_categories_come_back_sorted_by_name() -> None:
    results = [
        result("docker", Status.MATCHED, 0.25),
        result("python", Status.MATCHED, 0.25),
        result("sql", Status.MATCHED, 0.25),
        result("pandas", Status.MATCHED, 0.25),
    ]

    coverage = category_coverage(results, CATALOG)

    assert list(coverage) == sorted(coverage)
    assert list(coverage) == ["data", "devops", "language"]


def test_everything_matched_gives_one_hundred_everywhere() -> None:
    results = [
        result("python", Status.MATCHED, 0.25),
        result("sql", Status.MATCHED, 0.25),
        result("pandas", Status.MATCHED, 0.25),
        result("docker", Status.MATCHED, 0.25),
    ]

    coverage = category_coverage(results, CATALOG)

    assert set(coverage.values()) == {100.0}


def test_nothing_matched_gives_zero_everywhere() -> None:
    results = [
        result("python", Status.POTENTIALLY_MISSING, 0.5),
        result("sql", Status.POTENTIALLY_MISSING, 0.5),
    ]

    coverage = category_coverage(results, CATALOG)

    assert set(coverage.values()) == {0.0}


def test_no_results_gives_no_categories() -> None:
    assert category_coverage([], CATALOG) == {}
