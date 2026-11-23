"""Download the embedding model into the local Hugging Face cache.

Usage (from ``backend/``, needs the ``semantic`` extra and network access)::

    python -m scripts.download_model                    # Settings.embedding_model
    python -m scripts.download_model --model NAME

Run at image build time so the container never needs the network to start.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from app.core.config import get_settings
from app.ml.semantic import ModelUnavailable, SentenceTransformerEncoder


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument(
        "--model", default=None, help="model id (default: Settings.embedding_model)"
    )
    args = parser.parse_args(argv)
    name = args.model or get_settings().embedding_model
    try:
        vectors = SentenceTransformerEncoder(name).encode(["warm-up sentence"])
    except ModelUnavailable as exc:
        print(f"Could not download or load the model: {exc}", file=sys.stderr)
        return 1
    print(f"{name}: ready ({vectors.shape[1]}-dimensional embeddings)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
