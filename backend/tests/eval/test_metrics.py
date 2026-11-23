"""Evaluation statistics and the pure parts of the keyword-versus-hybrid comparison."""

from __future__ import annotations

import pytest

from scripts.compare_tiers import (
    CaseData,
    case_counts,
    hybrid_counts,
    hybrid_predicted,
    keyword_counts,
    sweep,
    uncertain_counts,
)
from scripts.metrics import bootstrap_ci, choose_threshold, micro_prf, paired_bootstrap_diff


def test_micro_prf_known_values() -> None:
    assert micro_prf(8, 2, 2) == pytest.approx((0.8, 0.8, 0.8))
    assert micro_prf(3, 0, 1) == pytest.approx((1.0, 0.75, 6 / 7))


@pytest.mark.parametrize("counts", [(0, 0, 0), (0, 4, 0), (0, 0, 5), (0, 3, 3)])
def test_micro_prf_never_divides_by_zero(counts: tuple[int, int, int]) -> None:
    precision, recall, f1 = micro_prf(*counts)

    assert 0.0 <= precision <= 1.0 and 0.0 <= recall <= 1.0 and f1 == 0.0


CASES = [(3, 1, 1), (2, 0, 2), (4, 1, 0), (1, 2, 1), (3, 0, 0), (2, 1, 1)]


def test_bootstrap_is_deterministic_for_a_seed_and_differs_across_seeds() -> None:
    a = bootstrap_ci(CASES, n=500, seed=7)
    b = bootstrap_ci(CASES, n=500, seed=7)
    c = bootstrap_ci(CASES, n=500, seed=8)

    assert a == b
    assert a != c


def test_the_interval_brackets_the_point_estimate_and_orders_its_ends() -> None:
    interval = bootstrap_ci(CASES, n=1000, seed=7)
    point = micro_prf(*(sum(c[i] for c in CASES) for i in range(3)))

    for index, name in enumerate(("precision", "recall", "f1")):
        low, high = interval[name]
        assert low <= point[index] <= high
        assert 0.0 <= low <= high <= 1.0


def test_more_cases_give_a_narrower_interval() -> None:
    few = bootstrap_ci(CASES, n=1000, seed=7)["f1"]
    many = bootstrap_ci(CASES * 10, n=1000, seed=7)["f1"]

    assert (many[1] - many[0]) < (few[1] - few[0])


def test_a_perfect_classifier_has_a_degenerate_interval_at_one() -> None:
    assert bootstrap_ci([(3, 0, 0)] * 5, n=200, seed=7)["f1"] == (1.0, 1.0)


def test_identical_tiers_have_a_zero_difference_interval() -> None:
    diff = paired_bootstrap_diff(CASES, CASES, n=300, seed=7)

    assert diff["f1"] == (0.0, 0.0)


def test_a_tier_that_is_better_on_every_case_is_significantly_better() -> None:
    worse = [(1, 1, 3)] * 8
    better = [(3, 1, 1)] * 8

    low, high = paired_bootstrap_diff(worse, better, n=500, seed=7)["recall"]

    assert 0.0 < low <= high


def test_choose_threshold_takes_the_best_f1_and_prefers_the_higher_threshold_on_ties() -> None:
    assert choose_threshold({0.6: 0.7, 0.7: 0.8, 0.8: 0.75}) == 0.7
    assert choose_threshold({0.6: 0.8, 0.7: 0.8, 0.8: 0.8}) == 0.8
    with pytest.raises(ValueError):
        choose_threshold({})


# ------------------------------------------------------------ the comparison's pure parts

REQUIRED = frozenset({"python", "sql", "docker", "git"})


def case(
    matched: set[str], truth: set[str], similarity: dict[str, float], split: str = "dev"
) -> CaseData:
    return CaseData("c", split, REQUIRED, frozenset(truth), frozenset(matched), similarity)


def test_case_counts_are_tp_fp_fn() -> None:
    assert case_counts(REQUIRED, frozenset({"python", "sql"}), frozenset({"python", "docker"})) == (
        1,
        1,
        1,
    )


def test_keyword_counts_use_only_the_matched_skills() -> None:
    data = case({"python"}, {"python", "docker"}, {"docker": 0.9})

    assert keyword_counts(data) == (1, 0, 1)


def test_hybrid_adds_skills_at_or_above_the_threshold_and_never_drops_a_match() -> None:
    data = case({"python"}, {"python", "docker"}, {"sql": 0.5, "docker": 0.8, "git": 0.8})

    assert hybrid_predicted(data, 0.8) == frozenset({"python", "docker", "git"})
    assert hybrid_predicted(data, 0.81) == frozenset({"python"})
    assert hybrid_predicted(data, 0.0) >= data.matched


def test_hybrid_recovers_a_missed_skill_and_pays_for_a_wrong_one() -> None:
    data = case({"python"}, {"python", "docker"}, {"docker": 0.8, "git": 0.8})

    assert hybrid_counts(data, 0.8) == (2, 1, 0)  # docker found (tp), git wrong (fp)
    assert keyword_counts(data) == (1, 0, 1)


def test_uncertain_counts_report_how_many_uncertain_skills_were_truly_present() -> None:
    data = case({"python"}, {"python", "docker"}, {"docker": 0.8, "git": 0.8})

    assert uncertain_counts(data, 0.8) == (2, 1)
    assert uncertain_counts(data, 0.9) == (0, 0)


def test_sweep_reports_each_threshold_with_its_metrics() -> None:
    rows = sweep(
        [case({"python"}, {"python", "docker"}, {"docker": 0.8, "git": 0.7})],
        [0.6, 0.75, 0.9],
    )

    assert [row.threshold for row in rows] == [0.6, 0.75, 0.9]
    by_threshold = {row.threshold: row for row in rows}
    assert by_threshold[0.6].uncertain == 2 and by_threshold[0.6].uncertain_present == 1
    assert by_threshold[0.75].f1 > by_threshold[0.6].f1  # the wrong skill drops out at 0.75
    assert by_threshold[0.9].recall == pytest.approx(0.5)  # docker no longer reaches it
