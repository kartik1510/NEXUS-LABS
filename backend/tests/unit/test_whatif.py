"""What-if simulator: the score if one more skill were matched."""

import pytest

from app.ml.catalog import Catalog, Skill
from app.ml.classifier import SkillResult, Status, keyword_score
from app.ml.whatif import UnknownSkill, what_if


def skill(skill_id: str, name: str = "Python") -> Skill:
    return Skill(id=skill_id, name=name, category="language", aliases=(), description="A skill")


def catalog(*skills: Skill) -> Catalog:
    return Catalog(
        skills={s.id: s for s in skills},
        jobs={},
        resources=(),
        taxonomy_version="test",
    )


def result(skill_id: str, status: Status, weight: float) -> SkillResult:
    return SkillResult(skill_id, status, weight, None)


RESULTS = [
    result("python", Status.MATCHED, 0.60),
    result("sql", Status.POTENTIALLY_MISSING, 0.32),
    result("docker", Status.POTENTIALLY_MISSING, 0.08),
]
CATALOG = catalog(skill("python"), skill("sql"), skill("docker"), skill("kubernetes"))


def test_adding_a_gap_raises_the_score_by_that_skill_s_weight() -> None:
    outcome = what_if(RESULTS, "docker", CATALOG)

    assert outcome.before == pytest.approx(60.0)
    assert outcome.after == pytest.approx(68.0)
    assert outcome.delta == pytest.approx(8.0)
    assert outcome.added_skill_id == "docker"


def test_before_is_the_same_number_the_result_shows() -> None:
    outcome = what_if(RESULTS, "docker", CATALOG)

    assert outcome.before == pytest.approx(keyword_score(RESULTS))


def test_adding_an_already_matched_skill_changes_nothing() -> None:
    outcome = what_if(RESULTS, "python", CATALOG)

    assert outcome.delta == pytest.approx(0.0)
    assert outcome.after == pytest.approx(outcome.before)


def test_adding_a_skill_the_role_does_not_ask_for_changes_nothing() -> None:
    outcome = what_if(RESULTS, "kubernetes", CATALOG)

    assert outcome.delta == pytest.approx(0.0)
    assert outcome.after == pytest.approx(outcome.before)
    assert outcome.added_skill_id == "kubernetes"


def test_adding_an_unknown_skill_is_rejected() -> None:
    with pytest.raises(UnknownSkill):
        what_if(RESULTS, "cobol", CATALOG)


def test_adding_an_uncertain_skill_counts_it_as_matched() -> None:
    uncertain = [
        result("python", Status.MATCHED, 0.60),
        result("sql", Status.UNCERTAIN, 0.32),
        result("docker", Status.POTENTIALLY_MISSING, 0.08),
    ]

    outcome = what_if(uncertain, "sql", CATALOG)

    # The keyword score never counted "uncertain"; treating it as matched adds its full weight.
    assert outcome.before == pytest.approx(60.0)
    assert outcome.after == pytest.approx(92.0)


def test_adding_to_an_empty_result_set_is_a_no_op() -> None:
    outcome = what_if([], "docker", CATALOG)

    assert outcome.before == pytest.approx(0.0)
    assert outcome.after == pytest.approx(0.0)
    assert outcome.delta == pytest.approx(0.0)
