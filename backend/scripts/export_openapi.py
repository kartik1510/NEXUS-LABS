"""Write the API's OpenAPI document, the single source of the frontend's TypeScript types.

Usage (from ``backend/``)::

    python -m scripts.export_openapi ../frontend/openapi.json   # write a file
    python -m scripts.export_openapi                            # print to stdout
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.main import create_app
from app.services.analysis_service import UnavailableTier


def build_openapi() -> dict[str, Any]:
    # A placeholder tier: writing the schema analyses nothing, so the model is never loaded.
    app = create_app(Settings(_env_file=None, database_url="sqlite://"), semantic=UnavailableTier())
    return app.openapi()


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    text = json.dumps(build_openapi(), indent=2, sort_keys=True) + "\n"
    if args:
        Path(args[0]).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
