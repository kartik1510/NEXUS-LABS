"""Stage 3a: weighted coverage score S = 100 * sum(w_i * m_i) / sum(w_i)."""

import math
import random

import pytest

from app.ml.scorer import coverage_score, potential_coverage, validate_weights


def test_all_matched_is_100() -> None:
    assert coverage_score({"a": 0.5, "b": 0.5}, {"a", "b"}) == 100.0


def test_none_matched_is_0() -> None:
    assert coverage_score({"a": 0.5, "b": 0.5}, set()) == 0.0


def test_known_value() -> None:
    weights = {"a": 0.25, "b": 0.15, "c": 0.60}

    assert coverage_score(weights, {"a", "b"}) == pytest.approx(40.0)


def test_weights_need_not_sum_to_one() -> None:
    assert coverage_score({"a": 2.0, "b": 6.0}, {"a"}) == pytest.approx(25.0)


def test_unknown_matched_ids_are_ignored() -> None:
    assert coverage_score({"a": 1.0}, {"a", "ghost"}) == 100.0


def test_always_clamped_to_0_100() -> None:
    rng = random.Random(7)
    for _ in range(300):
        weights = {f"s{i}": rng.random() for i in range(rng.randint(1, 12))}
        weights["anchor"] = 0.5  # keeps the total strictly positive
        matched = {k for k in weights if rng.random() < 0.5}
        assert 0.0 <= coverage_score(weights, matched) <= 100.0


@pytest.mark.parametrize(
    "weights",
    [
        {"a": -0.1, "b": 1.1},
        {"a": math.nan, "b": 1.0},
        {"a": math.inf, "b": 1.0},
        {"a": -math.inf},
        {"a": 0.0, "b": 0.0},
        {},
    ],
)
def test_rejects_negative_non_finite_and_zero_sum_weights(weights: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="weight"):
        validate_weights(weights)
    with pytest.raises(ValueError, match="weight"):
        coverage_score(weights, set())


def test_a_single_zero_weight_is_allowed_when_total_is_positive() -> None:
    assert coverage_score({"a": 0.0, "b": 1.0}, {"b"}) == 100.0


def test_potential_coverage_counts_uncertain_at_half_weight() -> None:
    weights = {"a": 0.5, "b": 0.3, "c": 0.2}

    assert potential_coverage(weights, {"a"}, {"b"}) == pytest.approx(65.0)


def test_matched_wins_over_uncertain_for_the_same_skill() -> None:
    assert potential_coverage({"a": 1.0}, {"a"}, {"a"}) == 100.0
