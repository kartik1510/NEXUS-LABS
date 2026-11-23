"""The real embedding model. Skipped unless BAAI/bge-small-en-v1.5 is already in the local cache,
so ``make test`` never downloads anything. Run ``uv run python -m scripts.download_model`` first."""

from __future__ import annotations

import numpy as np
import pytest

from app.ml.catalog import Skill
from app.ml.semantic import SentenceTransformerEncoder, skill_text

MODEL = "BAAI/bge-small-en-v1.5"

pytestmark = pytest.mark.model


def _cached() -> bool:
    try:
        from huggingface_hub import try_to_load_from_cache
    except ImportError:
        return False
    return isinstance(try_to_load_from_cache(MODEL, "config.json"), str)


if not _cached():
    pytest.skip(f"{MODEL} is not in the local Hugging Face cache", allow_module_level=True)


@pytest.fixture(scope="module")
def encoder() -> SentenceTransformerEncoder:
    return SentenceTransformerEncoder(MODEL, local_files_only=True)


def test_vectors_are_384_dimensional_and_unit_length(encoder: SentenceTransformerEncoder) -> None:
    vectors = encoder.encode(["Packaged the app so it runs anywhere.", "I enjoy bird watching."])

    assert vectors.shape == (2, 384)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-4)


def test_a_paraphrase_is_closer_to_the_skill_than_an_unrelated_sentence(
    encoder: SentenceTransformerEncoder,
) -> None:
    docker = Skill(
        "docker",
        "Docker",
        "devops",
        ("containerization",),
        "Packaging applications into containers for reproducible deployment",
    )
    skill_vec, near, far = encoder.encode(
        [
            skill_text(docker),
            "Packaged each service into an image so it runs the same on any laptop or server.",
            "On weekends I enjoy bird watching and cycling.",
        ]
    )

    assert float(skill_vec @ near) > float(skill_vec @ far) + 0.1
