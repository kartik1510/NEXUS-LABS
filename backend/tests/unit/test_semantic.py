"""Semantic tier: chunking, the skill-vector cache and the uncertain-skill search.

Uses a deterministic stub encoder so the logic is tested exactly, without a model download.
"""

from __future__ import annotations

import zlib
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest

from app.ml.catalog import Skill
from app.ml.semantic import (
    MAX_CHUNK_TOKENS,
    MAX_CHUNKS,
    ModelUnavailable,
    SentenceTransformerEncoder,
    chunk_resume,
    find_uncertain,
    skill_text,
    skill_vectors,
)

DIM = 4


class StubEncoder:
    """Planted unit vectors for known texts; otherwise a basis vector chosen by a stable hash.

    Planted vectors are returned exactly as given (no re-normalising), so similarities are exact.
    """

    def __init__(self, planted: dict[str, Sequence[float]] | None = None) -> None:
        self.planted = planted or {}
        self.calls: list[list[str]] = []

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        self.calls.append(list(texts))
        rows = []
        for text in texts:
            if text in self.planted:
                rows.append(list(self.planted[text]))
            else:
                basis = [0.0] * DIM
                basis[zlib.crc32(text.encode()) % DIM] = 1.0
                rows.append(basis)
        return np.array(rows, dtype=np.float32).reshape(len(rows), DIM)


def skill(skill_id: str, description: str = "d") -> Skill:
    return Skill(skill_id, skill_id.title(), "devops", ("alias",), description)


# ---------------------------------------------------------------- chunk_resume


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def test_sentences_and_bullets_become_separate_chunks() -> None:
    text = "One sentence. Another one.\nThird thing; fourth thing\n- fifth"

    pieces = [text[s:e] for s, e in chunk_resume(text)]

    assert pieces == ["One sentence.", "Another one.", "Third thing", "fourth thing", "- fifth"]


def test_chunk_offsets_index_the_text_with_no_surrounding_whitespace() -> None:
    text = "  Leading space.   \n\n  Next one  "

    for start, end in chunk_resume(text):
        chunk = text[start:end]
        assert chunk == chunk.strip() and chunk


def test_a_chunk_of_exactly_the_limit_stays_whole_and_one_more_word_splits_it() -> None:
    exact = words(MAX_CHUNK_TOKENS)
    over = words(MAX_CHUNK_TOKENS + 1)

    assert len(chunk_resume(exact)) == 1
    assert len(chunk_resume(over)) == 2


def test_no_chunk_ever_exceeds_the_token_limit_and_no_word_is_lost() -> None:
    text = words(MAX_CHUNK_TOKENS * 2 + 22, "long")

    chunks = [text[s:e] for s, e in chunk_resume(text)]

    assert all(len(c.split()) <= MAX_CHUNK_TOKENS for c in chunks)
    assert " ".join(chunks).split() == text.split()


@pytest.mark.parametrize("text", ["", "   ", "\n\n", " . ; \n"])
def test_empty_or_punctuation_only_text_has_no_chunks(text: str) -> None:
    spans = chunk_resume(text)

    assert all(text[s:e].strip(" .;") for s, e in spans)


# ---------------------------------------------------------------- skill_vectors


def test_every_skill_is_encoded_once_in_one_batch(tmp_path: Path) -> None:
    encoder = StubEncoder()
    skills = {s.id: s for s in [skill("docker"), skill("linux"), skill("git")]}

    vectors = skill_vectors(skills, encoder, tmp_path, "stub-model")

    assert set(vectors) == {"docker", "linux", "git"}
    assert len(encoder.calls) == 1 and sorted(encoder.calls[0]) == sorted(
        skill_text(s) for s in skills.values()
    )
    assert all(v.shape == (DIM,) for v in vectors.values())


def test_a_second_call_is_served_from_the_cache_without_encoding(tmp_path: Path) -> None:
    skills = {s.id: s for s in [skill("docker"), skill("linux")]}
    first = skill_vectors(skills, StubEncoder(), tmp_path, "stub-model")
    again = StubEncoder()

    second = skill_vectors(skills, again, tmp_path, "stub-model")

    assert again.calls == []
    assert all(np.array_equal(first[k], second[k]) for k in first)
    assert list(tmp_path.glob("*.npz"))


def test_changing_one_skill_re_encodes_only_that_skill(tmp_path: Path) -> None:
    skill_vectors(
        {"docker": skill("docker"), "linux": skill("linux")}, StubEncoder(), tmp_path, "m"
    )
    encoder = StubEncoder()

    skill_vectors(
        {"docker": skill("docker"), "linux": skill("linux", "a different description")},
        encoder,
        tmp_path,
        "m",
    )

    assert len(encoder.calls) == 1
    assert encoder.calls[0] == [skill_text(skill("linux", "a different description"))]


def test_each_model_has_its_own_cache(tmp_path: Path) -> None:
    skills = {"docker": skill("docker")}
    skill_vectors(skills, StubEncoder(), tmp_path, "model-a")
    encoder = StubEncoder()

    skill_vectors(skills, encoder, tmp_path, "model-b")

    assert len(encoder.calls) == 1  # model-b has no cache yet
    assert len(list(tmp_path.glob("*.npz"))) == 2


def test_a_corrupt_cache_file_is_ignored_and_rebuilt(tmp_path: Path) -> None:
    skills = {"docker": skill("docker")}
    skill_vectors(skills, StubEncoder(), tmp_path, "m")
    for cache_file in tmp_path.glob("*.npz"):
        cache_file.write_bytes(b"this is not an npz file")
    encoder = StubEncoder()

    vectors = skill_vectors(skills, encoder, tmp_path, "m")

    assert set(vectors) == {"docker"}
    assert len(encoder.calls) == 1


def test_a_model_name_cannot_escape_the_cache_directory(tmp_path: Path) -> None:
    cache = tmp_path / "cache"

    skill_vectors({"docker": skill("docker")}, StubEncoder(), cache, "../../evil/model")

    assert all(p.parent == cache for p in cache.rglob("*") if p.is_file())
    assert not (tmp_path / "evil").exists()


# ---------------------------------------------------------------- find_uncertain

DOCKER_VEC = [1.0, 0.0, 0.0, 0.0]
LINUX_VEC = [0.0, 1.0, 0.0, 0.0]
HALF = [0.5, 0.8660254, 0.0, 0.0]  # cosine 0.5 with DOCKER_VEC, ~0.866 with LINUX_VEC


def vectors() -> dict[str, np.ndarray]:
    return {
        "docker": np.array(DOCKER_VEC, dtype=np.float32),
        "linux": np.array(LINUX_VEC, dtype=np.float32),
    }


def test_the_best_chunk_per_skill_is_the_evidence() -> None:
    text = "Packaged the app into images.\nI enjoy bird watching.\nAdministered servers daily."
    encoder = StubEncoder(
        {
            "Packaged the app into images.": [0.9, 0.0, 0.43588987, 0.0],
            "I enjoy bird watching.": [0.0, 0.0, 1.0, 0.0],
            "Administered servers daily.": [0.0, 0.95, 0.0, 0.31224990],
        }
    )

    found = find_uncertain(text, ["docker", "linux"], vectors(), encoder, 0.75)

    assert found["docker"].snippet == "Packaged the app into images."
    assert found["docker"].similarity == pytest.approx(0.9, abs=1e-4)
    assert found["linux"].snippet == "Administered servers daily."
    assert found["docker"].method == "semantic"


def test_a_similarity_exactly_at_the_threshold_counts() -> None:
    encoder = StubEncoder({"Packaged it.": HALF})

    at = find_uncertain("Packaged it.", ["docker"], vectors(), encoder, 0.5)
    above = find_uncertain("Packaged it.", ["docker"], vectors(), encoder, 0.5001)

    assert "docker" in at
    assert above == {}


def test_only_the_skills_asked_about_are_considered() -> None:
    encoder = StubEncoder({"Packaged it.": [0.9, 0.9, 0.0, 0.0]})

    found = find_uncertain("Packaged it.", ["linux"], vectors(), encoder, 0.1)

    assert set(found) == {"linux"}


def test_skills_without_a_vector_are_skipped_not_an_error() -> None:
    found = find_uncertain(
        "Anything.", ["docker", "ghost"], {"docker": vectors()["docker"]}, StubEncoder(), -1.0
    )

    assert set(found) <= {"docker"}


def test_evidence_is_the_whole_chunk_with_snippet_relative_offsets() -> None:
    text = "Intro line.\nPackaged the app into images."
    encoder = StubEncoder({"Packaged the app into images.": DOCKER_VEC})

    evidence = find_uncertain(text, ["docker"], vectors(), encoder, 0.9)["docker"]

    assert (evidence.start, evidence.end) == (0, len(evidence.snippet))
    assert evidence.snippet == "Packaged the app into images."


def test_long_chunks_are_cut_to_the_snippet_limit() -> None:
    chunk = "x" * 400
    encoder = StubEncoder({chunk: DOCKER_VEC})

    evidence = find_uncertain(chunk, ["docker"], vectors(), encoder, 0.9)["docker"]

    assert len(evidence.snippet) == 240
    assert evidence.end == 240


@pytest.mark.parametrize("text", ["", "   \n  "])
def test_a_resume_with_no_text_finds_nothing_and_never_calls_the_encoder(text: str) -> None:
    encoder = StubEncoder()

    assert find_uncertain(text, ["docker"], vectors(), encoder, 0.0) == {}
    assert encoder.calls == []


def test_no_missing_skills_means_no_encoding_work() -> None:
    encoder = StubEncoder()

    assert find_uncertain("Something real.", [], vectors(), encoder, 0.0) == {}
    assert encoder.calls == []


def test_a_threshold_above_every_similarity_finds_nothing() -> None:
    assert find_uncertain("Hello there.", ["docker", "linux"], vectors(), StubEncoder(), 1.01) == {}


@pytest.mark.parametrize(
    "negated",
    [
        "Not familiar with Docker yet.",
        "I have no experience with Docker.",
        "Worked without Docker for years.",
        "Never used containers.",
        "Candidates lack Docker.",
    ],
)
def test_a_sentence_with_a_negation_cue_is_never_semantic_evidence(negated: str) -> None:
    """Negated sentences are about as close to a skill as affirmative ones, so they are skipped."""
    text = f"Packaged the app into images.\n{negated}"
    encoder = StubEncoder(
        {"Packaged the app into images.": [0.8, 0.0, 0.6, 0.0], negated: DOCKER_VEC}
    )

    found = find_uncertain(text, ["docker"], vectors(), encoder, 0.5)

    assert (
        found["docker"].snippet == "Packaged the app into images."
    )  # not the perfect-match negation


def test_if_only_negated_sentences_match_the_skill_stays_unmarked() -> None:
    encoder = StubEncoder({"No experience with Docker.": DOCKER_VEC})

    assert find_uncertain("No experience with Docker.", ["docker"], vectors(), encoder, 0.5) == {}


def test_a_word_that_merely_contains_a_cue_is_not_a_negation() -> None:
    text = (
        "Knowledge of notation systems and nodes."  # 'no' inside 'knowledge', 'notation', 'nodes'
    )
    encoder = StubEncoder({text: DOCKER_VEC})

    assert "docker" in find_uncertain(text, ["docker"], vectors(), encoder, 0.5)


# ---------------------------------------------------------------- the real encoder class


def test_loading_is_lazy_and_a_missing_model_is_model_unavailable(tmp_path: Path) -> None:
    encoder = SentenceTransformerEncoder(
        str(tmp_path / "no-such-model"), local_files_only=True
    )  # no error yet

    with pytest.raises(ModelUnavailable):
        encoder.encode(["hello"])


def test_encoding_nothing_needs_no_model(tmp_path: Path) -> None:
    encoder = SentenceTransformerEncoder(str(tmp_path / "no-such-model"), local_files_only=True)

    assert encoder.encode([]).shape[0] == 0


def test_only_the_first_chunks_of_a_very_long_resume_are_encoded() -> None:
    text = ". ".join(f"Sentence number {i} about nothing much" for i in range(MAX_CHUNKS + 300))
    encoder = StubEncoder()

    find_uncertain(text, ["docker"], vectors(), encoder, 0.5)

    assert len(chunk_resume(text)) > MAX_CHUNKS  # the premise: there really are more
    assert len(encoder.calls[0]) == MAX_CHUNKS


def test_a_resume_with_fewer_chunks_than_the_limit_is_encoded_whole() -> None:
    text = ". ".join(f"Sentence number {i} about nothing much" for i in range(20))
    encoder = StubEncoder()

    find_uncertain(text, ["docker"], vectors(), encoder, 0.5)

    assert len(encoder.calls[0]) == len(chunk_resume(text))
