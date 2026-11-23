"""Learning roadmap: the gaps in the order they should be learned."""

import pytest

from app.ml.catalog import Catalog, Skill
from app.ml.classifier import SkillResult, Status
from app.ml.roadmap import build_roadmap


def skill(skill_id: str, prerequisites: tuple[str, ...] = ()) -> Skill:
    return Skill(
        id=skill_id,
        name=skill_id.replace("-", " ").title(),
        category="language",
        aliases=(),
        description="A skill",
        prerequisites=prerequisites,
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
    skill("python"),
    skill("sql"),
    skill("postgresql", ("sql",)),
    skill("docker", ("linux",)),
    skill("linux"),
    skill("react"),
)


def test_matched_skills_are_not_in_the_roadmap() -> None:
    results = [
        result("python", Status.MATCHED, 0.5),
        result("sql", Status.POTENTIALLY_MISSING, 0.5),
    ]

    roadmap = build_roadmap(results, CATALOG)

    assert [step.skill_id for step in roadmap] == ["sql"]


def test_gaps_are_ordered_by_weight_descending() -> None:
    # react and python have no prerequisites, so only the weight decides their order.
    results = [
        result("python", Status.POTENTIALLY_MISSING, 0.1),
        result("react", Status.POTENTIALLY_MISSING, 0.5),
    ]

    roadmap = build_roadmap(results, CATALOG)

    assert [step.skill_id for step in roadmap] == ["react", "python"]


def test_an_unmet_prerequisite_comes_before_its_dependent() -> None:
    results = [
        result("python", Status.MATCHED, 0.4),
        result("sql", Status.POTENTIALLY_MISSING, 0.1),
        result("postgresql", Status.POTENTIALLY_MISSING, 0.5),
    ]

    roadmap = build_roadmap(results, CATALOG)

    # PostgreSQL carries the bigger weight, but SQL is what you learn first.
    assert [step.skill_id for step in roadmap] == ["sql", "postgresql"]


def test_a_matched_prerequisite_is_not_listed() -> None:
    results = [
        result("sql", Status.MATCHED, 0.4),
        result("postgresql", Status.POTENTIALLY_MISSING, 0.6),
    ]

    roadmap = build_roadmap(results, CATALOG)

    assert [step.skill_id for step in roadmap] == ["postgresql"]


def test_a_prerequisite_the_role_does_not_ask_for_is_still_listed() -> None:
    results = [result("docker", Status.POTENTIALLY_MISSING, 1.0)]

    roadmap = build_roadmap(results, CATALOG)

    assert [step.skill_id for step in roadmap] == ["linux", "docker"]
    linux = roadmap[0]
    assert linux.required is False
    assert linux.weight == pytest.approx(0.0)


def test_a_step_that_the_role_asks_for_is_marked_required() -> None:
    results = [result("postgresql", Status.POTENTIALLY_MISSING, 0.5)]

    roadmap = build_roadmap(results, CATALOG)

    assert [step.skill_id for step in roadmap] == ["sql", "postgresql"]
    assert roadmap[-1].required is True
    assert roadmap[-1].weight == pytest.approx(0.5)


def test_each_skill_appears_once_even_when_two_gaps_need_it() -> None:
    results = [
        result("sql", Status.POTENTIALLY_MISSING, 0.2),
        result("postgresql", Status.POTENTIALLY_MISSING, 0.5),
    ]

    roadmap = build_roadmap(results, CATALOG)

    assert [step.skill_id for step in roadmap] == ["sql", "postgresql"]
    assert len({step.skill_id for step in roadmap}) == len(roadmap)


def test_an_uncertain_prerequisite_still_earns_a_step() -> None:
    results = [
        result("sql", Status.UNCERTAIN, 0.4),
        result("postgresql", Status.POTENTIALLY_MISSING, 0.6),
    ]

    roadmap = build_roadmap(results, CATALOG)

    assert [step.skill_id for step in roadmap] == ["sql", "postgresql"]


def test_uncertain_skills_are_not_gaps_on_their_own() -> None:
    results = [result("sql", Status.UNCERTAIN, 0.4)]

    roadmap = build_roadmap(results, CATALOG)

    assert roadmap == []


def test_the_roadmap_is_empty_when_nothing_is_missing() -> None:
    results = [result("python", Status.MATCHED, 1.0)]

    assert build_roadmap(results, CATALOG) == []


def test_a_prerequisite_cycle_does_not_hang() -> None:
    cyclic = catalog(skill("a", ("b",)), skill("b", ("a",)))
    results = [result("a", Status.POTENTIALLY_MISSING, 1.0)]

    roadmap = build_roadmap(results, cyclic)

    assert [step.skill_id for step in roadmap] == ["b", "a"]
