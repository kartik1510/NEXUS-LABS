"""The semantic tier as the service uses it: warm-up, in-memory skill vectors, failure state.

Every analysis runs it. ``create_app`` imports this module lazily, so that starting the app with
its own tier (tests, the OpenAPI export) never loads the model libraries.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path

from app.core.config import Settings
from app.core.errors import ModelUnavailable
from app.ml.catalog import Catalog, Skill
from app.ml.classifier import Evidence
from app.ml.semantic import (
    Encoder,
    SentenceTransformerEncoder,
    Vector,
    find_uncertain,
    skill_vectors,
)

logger = logging.getLogger("nexuslabs.semantic")


class SemanticTier:
    """``status`` is ``idle`` (not loaded yet), ``ready`` or ``failed`` (retried on next use)."""

    def __init__(
        self,
        encoder: Encoder,
        skills: Mapping[str, Skill],
        cache_dir: Path,
        model_name: str,
        threshold: float,
    ) -> None:
        self._encoder = encoder
        self._skills = skills
        self._cache_dir = cache_dir
        self._model_name = model_name
        self._threshold = threshold
        self._vectors: dict[str, Vector] | None = None
        self._status = "idle"
        self._lock = threading.Lock()

    @property
    def status(self) -> str:
        return self._status

    def warm(self) -> None:
        """Load the model and the skill vectors (a no-op once done). Raises ModelUnavailable."""
        with self._lock:
            if self._vectors is None:
                try:
                    vectors = skill_vectors(
                        self._skills, self._encoder, self._cache_dir, self._model_name
                    )
                    # Vectors cached on disk need no model, so use it once here. Otherwise the
                    # first upload waits for it to load, and /ready says ready before it is.
                    self._encoder.encode(["warm-up"])
                except ModelUnavailable:
                    self._status = "failed"
                    raise
                self._vectors = vectors
            self._status = "ready"

    def find(self, text: str, missing_skill_ids: Sequence[str]) -> Mapping[str, Evidence]:
        self.warm()
        vectors = self._vectors
        if vectors is None:  # warm() either set it or raised; this keeps the types honest
            raise ModelUnavailable("the skill vectors are not loaded")
        try:
            found = find_uncertain(text, missing_skill_ids, vectors, self._encoder, self._threshold)
        except ModelUnavailable:
            self._status = "failed"
            raise
        self._status = "ready"
        return found


def build_semantic_tier(catalog: Catalog, settings: Settings) -> SemanticTier:
    """The real tier: the configured model, its vectors cached under ``data/cache``."""
    return SemanticTier(
        SentenceTransformerEncoder(settings.embedding_model),
        catalog.skills,
        settings.data_dir / "cache",
        settings.embedding_model,
        settings.semantic_threshold,
    )
