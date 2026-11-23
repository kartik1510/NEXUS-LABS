"""Stage 4 (Phase C): find skills the resume describes without using their usual keyword.

For every skill without a keyword hit, take the resume sentence whose embedding is closest to
the skill's embedding. At or above a threshold the skill is ``uncertain``, with that sentence
and its similarity as evidence. This tier never changes the headline keyword score; it adds
candidates and a separate, labelled "potential" score.

Imports ``numpy`` (and, inside the real encoder only, ``sentence_transformers``), which come
from the optional ``semantic`` dependency group: import this module lazily.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray

from app.core.errors import ModelUnavailable
from app.ml.catalog import Skill
from app.ml.classifier import Evidence
from app.ml.extractor import MAX_SNIPPET_CHARS, NEGATION_CUES
from app.ml.normalize import sentence_spans

__all__ = [
    "MAX_CHUNK_TOKENS",
    "Encoder",
    "ModelUnavailable",
    "SentenceTransformerEncoder",
    "chunk_resume",
    "find_uncertain",
    "skill_text",
    "skill_vectors",
]

logger = logging.getLogger("skillbridge.semantic")

# "Tokens" are whitespace-separated words here: a stable proxy that keeps every chunk well under
# the embedding model's own 512-token limit.
# The most resume chunks encoded per analysis. A real resume has a few dozen; the cap keeps a
# pathological one (thousands of tiny sentences) from costing seconds of embedding time.
MAX_CHUNKS = 400
MAX_CHUNK_TOKENS = 64

Vector = NDArray[np.float32]
_CACHE_LOCK = threading.Lock()


class Encoder(Protocol):
    def encode(self, texts: Sequence[str]) -> NDArray[np.float32]:
        """One L2-normalised row per text."""


class SentenceTransformerEncoder:
    """Loads the model lazily on first use; any failure becomes :class:`ModelUnavailable`."""

    def __init__(self, model_name: str, *, local_files_only: bool = False) -> None:
        self._model_name = model_name
        self._local_files_only = local_files_only
        self._model: Any = None
        self._lock = threading.Lock()

    def _load(self) -> Any:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    try:
                        from sentence_transformers import SentenceTransformer

                        self._model = SentenceTransformer(
                            self._model_name, device="cpu", local_files_only=self._local_files_only
                        )
                    except Exception:
                        # The cause can quote paths or hub responses; keep only the model name.
                        raise ModelUnavailable(f"could not load {self._model_name!r}") from None
        return self._model

    def encode(self, texts: Sequence[str]) -> NDArray[np.float32]:
        if len(texts) == 0:
            return np.zeros((0, 0), dtype=np.float32)
        model = self._load()
        try:
            vectors = model.encode(
                list(texts),
                normalize_embeddings=True,
                convert_to_numpy=True,
                batch_size=32,
                show_progress_bar=False,
            )
        except Exception:
            raise ModelUnavailable(f"{self._model_name!r} failed while encoding") from None
        return np.asarray(vectors, dtype=np.float32)


def chunk_resume(text: str, max_tokens: int = MAX_CHUNK_TOKENS) -> list[tuple[int, int]]:
    """Spans of the sentences and bullets in ``text``, each at most ``max_tokens`` words."""
    chunks: list[tuple[int, int]] = []
    for start, end in sentence_spans(text):
        segment = text[start:end]
        core = segment.strip()
        if not core or not re.search(r"\w", core):
            continue
        base = start + (len(segment) - len(segment.lstrip()))
        words = list(re.finditer(r"\S+", core))
        if len(words) <= max_tokens:
            chunks.append((base, base + len(core)))
            continue
        for first in range(0, len(words), max_tokens):
            group = words[first : first + max_tokens]
            chunks.append((base + group[0].start(), base + group[-1].end()))
    return chunks


_WORD = re.compile(r"\w+(?:['\u2019]\w+)*")


def _has_negation_cue(chunk: str) -> bool:
    """True if the chunk contains one of the keyword tier's negation cues as a whole word."""
    return any(word in NEGATION_CUES for word in _WORD.findall(chunk.lower()))


def skill_text(skill: Skill) -> str:
    """What gets embedded for a skill: its name, aliases and short description."""
    names = ", ".join((skill.name, *skill.aliases))
    return f"{names}. {skill.description}"


def _cache_file(cache_dir: Path, model_name: str) -> Path:
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", model_name).strip("._") or "model"
    return cache_dir / f"skill-vectors-{slug}.npz"


def _read_cache(path: Path) -> dict[str, Vector]:
    try:
        with np.load(path, allow_pickle=False) as stored:
            return {key: np.asarray(stored[key], dtype=np.float32) for key in stored.files}
    except Exception:  # missing, truncated or not an npz: start fresh
        return {}


def _write_cache(path: Path, vectors: Mapping[str, Vector]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.parent / (path.name + ".tmp.npz")
        np.savez_compressed(temporary, **vectors)  # type: ignore[arg-type]
        os.replace(temporary, path)
    except OSError as exc:  # a read-only filesystem must not break analyses
        logger.warning("could not write the skill-vector cache: %s", type(exc).__name__)


def skill_vectors(
    skills: Mapping[str, Skill], encoder: Encoder, cache_dir: Path, model_name: str
) -> dict[str, Vector]:
    """One vector per skill, cached on disk per model; only missing entries are encoded."""
    keys = {
        skill_id: hashlib.sha256(f"{model_name}\0{skill_text(skill)}".encode()).hexdigest()
        for skill_id, skill in skills.items()
    }
    path = _cache_file(cache_dir, model_name)
    with _CACHE_LOCK:
        cached = _read_cache(path)
        missing = [skill_id for skill_id, key in keys.items() if key not in cached]
        if missing:
            encoded = encoder.encode([skill_text(skills[skill_id]) for skill_id in missing])
            for skill_id, vector in zip(missing, encoded, strict=True):
                cached[keys[skill_id]] = np.asarray(vector, dtype=np.float32)
            # Keep only current entries so the cache does not grow with stale descriptions.
            current = {key: cached[key] for key in keys.values()}
            _write_cache(path, current)
        return {skill_id: cached[key] for skill_id, key in keys.items()}


def find_uncertain(
    text: str,
    missing_skill_ids: Iterable[str],
    vectors: Mapping[str, Vector],
    encoder: Encoder,
    threshold: float,
) -> dict[str, Evidence]:
    """Skills among ``missing_skill_ids`` whose best resume sentence reaches ``threshold``."""
    skill_ids = [skill_id for skill_id in missing_skill_ids if skill_id in vectors]
    if not skill_ids or not text.strip():
        return {}
    # A negated sentence ("Not familiar with scikit-learn") is about as close to the skill as an
    # affirmative one, so it is never used as evidence (the same cues the keyword tier uses).
    spans = [(s, e) for s, e in chunk_resume(text) if not _has_negation_cue(text[s:e])]
    spans = spans[:MAX_CHUNKS]
    if not spans:
        return {}
    chunk_vectors = encoder.encode([text[start:end] for start, end in spans])
    similarities = np.stack([vectors[skill_id] for skill_id in skill_ids]) @ chunk_vectors.T
    best = similarities.argmax(axis=1)
    found: dict[str, Evidence] = {}
    for row, skill_id in enumerate(skill_ids):
        similarity = float(similarities[row, best[row]])
        if similarity >= threshold:
            start, end = spans[int(best[row])]
            snippet = text[start:end][:MAX_SNIPPET_CHARS]
            found[skill_id] = Evidence(
                snippet=snippet,
                start=0,
                end=len(snippet),
                method="semantic",
                similarity=round(similarity, 4),
            )
    return found
