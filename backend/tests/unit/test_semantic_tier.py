"""SemanticTier: lazy warm-up, caching in memory, and failure states."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from app.core.errors import ModelUnavailable
from app.ml.catalog import Skill
from app.services.semantic_tier import SemanticTier


class CountingEncoder:
    def __init__(self, fail: bool = False) -> None:
        self.calls = 0
        self.fail = fail

    def encode(self, texts: Sequence[str]) -> NDArray[np.float32]:
        self.calls += 1
        if self.fail:
            raise ModelUnavailable("nope")
        out = np.zeros((len(texts), 4), dtype=np.float32)
        out[:, 0] = 1.0
        return out


SKILLS = {"docker": Skill("docker", "Docker", "devops", (), "Containers")}


def test_a_new_tier_is_idle_then_ready_after_warming(tmp_path: Path) -> None:
    tier = SemanticTier(CountingEncoder(), SKILLS, tmp_path, "m", 0.5)

    assert tier.status == "idle"
    tier.warm()

    assert tier.status == "ready"


def test_finding_warms_lazily_and_only_once(tmp_path: Path) -> None:
    encoder = CountingEncoder()
    tier = SemanticTier(encoder, SKILLS, tmp_path, "m", 0.5)

    tier.find("Something here.", ["docker"])
    calls_after_first = encoder.calls
    tier.find("Something else.", ["docker"])

    assert tier.status == "ready"
    assert encoder.calls == calls_after_first + 1  # only the resume chunks, never the skills again


def test_a_failed_load_is_reported_and_retried_on_the_next_use(tmp_path: Path) -> None:
    encoder = CountingEncoder(fail=True)
    tier = SemanticTier(encoder, SKILLS, tmp_path, "m", 0.5)

    with pytest.raises(ModelUnavailable):
        tier.find("Text.", ["docker"])
    assert tier.status == "failed"

    encoder.fail = False
    assert tier.find("Text.", ["docker"])  # recovered without a restart
    assert tier.status == "ready"


def test_warming_loads_the_model_even_when_the_skill_vectors_are_already_cached(
    tmp_path: Path,
) -> None:
    SemanticTier(CountingEncoder(), SKILLS, tmp_path, "m", 0.5).warm()  # writes the cache
    restarted = CountingEncoder()

    SemanticTier(restarted, SKILLS, tmp_path, "m", 0.5).warm()

    assert restarted.calls == 1  # otherwise the first upload waits for the model to load


def test_a_model_that_cannot_load_is_not_ready_even_with_cached_vectors(tmp_path: Path) -> None:
    SemanticTier(CountingEncoder(), SKILLS, tmp_path, "m", 0.5).warm()
    tier = SemanticTier(CountingEncoder(fail=True), SKILLS, tmp_path, "m", 0.5)

    with pytest.raises(ModelUnavailable):
        tier.warm()

    assert tier.status == "failed"
