"""Stand-in parsers for the sandbox tests. They run inside the worker process, so they live in
an importable module (a spawned process cannot see a function defined inside a test)."""

from __future__ import annotations

import os
import sys
import time

from app.parsing.resume import ParsedResume, ParseError

WEB_MODULES = {"numpy", "torch", "sqlalchemy", "fastapi", "starlette"}


def behave(data: bytes) -> ParsedResume:
    """Act on a keyword in the input: sleep, crash, fail, refuse, or report who is running."""
    if b"SLEEP" in data:
        time.sleep(60)
    if b"CRASH" in data:
        os._exit(3)
    if b"BOOM" in data:
        raise RuntimeError("CANARY-SECRET from inside the parser")
    if b"REFUSE" in data:
        raise ParseError("no_text_layer")
    if b"MODULES" in data:
        loaded = sorted(name for name in sys.modules if name.split(".")[0] in WEB_MODULES)
        return ParsedResume(text=",".join(loaded), page_count=None, kind="pdf")
    return ParsedResume(text=str(os.getpid()), page_count=None, kind="pdf")
