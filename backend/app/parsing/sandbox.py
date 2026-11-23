"""Parse untrusted resume files in a separate process with a memory limit and a deadline.

A resume is attacker-controlled input to PDF and ZIP/XML parsers. The cheap guards (file size,
page count, declared ZIP sizes) cannot see everything: a 400 KB PDF whose content stream inflates
to 400 MB costs the parsing process about 1 GB, and a 10 MB one can take the host down. Parsing
therefore happens in a worker process that

* is started with ``spawn``, so it holds none of the web app's memory (no database, no models),
* gives up its address space above ``memory_limit_mb`` (``RLIMIT_AS``; Linux and macOS), so a
  bomb fails inside the worker as a ``MemoryError`` that becomes ``corrupt_file``,
* is killed and replaced when a file takes longer than ``timeout_seconds`` or the worker dies,
* is replaced after ``recycle_after`` files, so a slow leak cannot eat into the limit, and
* answers in JSON, never pickle, so a compromised parser cannot run code in the API process.

Files are parsed one at a time (one worker, one lock): concurrent uploads queue behind each
other, which also bounds the memory the parsers can use at once to a single limit. On Windows
there is no ``resource`` module, so only the deadline applies there.
"""

from __future__ import annotations

import atexit
import importlib
import json
import multiprocessing
import threading
from collections.abc import Callable
from functools import cache
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess
from typing import Any, cast

from app.parsing.resume import ParsedResume, ParseError, detect_kind

DEFAULT_MEMORY_LIMIT_MB = 1024
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_RECYCLE_AFTER = 50
DEFAULT_TARGET = "app.parsing.resume:parse_resume"

_READY = b"ready"
_PARSE_CODES = frozenset(
    {"file_too_large", "unsupported_format", "too_many_pages", "no_text_layer", "corrupt_file"}
)


# --- inside the worker -----------------------------------------------------------------------


def _limit_memory(megabytes: int) -> None:
    try:
        import resource
    except ImportError:  # Windows has no `resource`: only the deadline protects there
        return
    limit = megabytes * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def _resolve(target: str) -> Callable[[bytes], ParsedResume]:
    module_name, _, function = target.partition(":")
    return cast(
        Callable[[bytes], ParsedResume], getattr(importlib.import_module(module_name), function)
    )


def _serve(connection: Connection, memory_limit_mb: int, target: str) -> None:
    """The worker's whole life: set the limit, say ready, then parse what arrives."""
    _limit_memory(memory_limit_mb)
    parse = _resolve(target)
    connection.send_bytes(_READY)
    while True:
        try:
            data = connection.recv_bytes()
        except (EOFError, OSError):
            return  # the API process went away
        unexpected = False
        try:
            parsed = parse(data)
            reply: dict[str, Any] = {
                "ok": {"text": parsed.text, "page_count": parsed.page_count, "kind": parsed.kind}
            }
        except ParseError as exc:
            reply = {"error": exc.code}
        except BaseException:  # noqa: BLE001 - MemoryError and the rest: report, drop the details
            reply, unexpected = {"error": "corrupt_file"}, True
        try:
            connection.send_bytes(json.dumps(reply).encode("utf-8"))
        except (OSError, MemoryError):
            return
        if unexpected:
            return  # state after an unexpected failure is not trusted: the API starts a new worker


# --- in the API process ----------------------------------------------------------------------


class ParserSandbox:
    """``parse(data)`` has the contract of :func:`app.parsing.resume.parse_resume`."""

    def __init__(
        self,
        *,
        memory_limit_mb: int = DEFAULT_MEMORY_LIMIT_MB,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        recycle_after: int = DEFAULT_RECYCLE_AFTER,
        target: str = DEFAULT_TARGET,
    ) -> None:
        self.memory_limit_mb = memory_limit_mb
        self.timeout_seconds = timeout_seconds
        self._recycle_after = recycle_after
        self._target = target
        self._context = multiprocessing.get_context("spawn")
        self._lock = threading.Lock()
        self._process: BaseProcess | None = None
        self._connection: Connection | None = None
        self._served = 0

    @property
    def pid(self) -> int | None:
        """The worker's process id, or None while no worker is running (it starts lazily)."""
        return self._process.pid if self._process is not None else None

    def parse(self, data: bytes) -> ParsedResume:
        detect_kind(data)  # size and magic number: cheap, so no worker is started for junk
        with self._lock:
            reply = self._exchange(data)
        ok = reply.get("ok")
        if isinstance(ok, dict) and ok.get("kind") in ("pdf", "docx"):
            return ParsedResume(
                text=str(ok.get("text", "")),
                page_count=ok.get("page_count") if isinstance(ok.get("page_count"), int) else None,
                kind=ok["kind"],
            )
        code = reply.get("error")
        raise ParseError(code if code in _PARSE_CODES else "corrupt_file")

    def close(self) -> None:
        """Stop the worker. The next file starts a new one."""
        with self._lock:
            self._stop()

    # -- internals (callers hold the lock) --

    def _exchange(self, data: bytes) -> dict[str, Any]:
        try:
            connection = self._worker()
            connection.send_bytes(data)
            if not connection.poll(self.timeout_seconds):
                raise TimeoutError
            reply = json.loads(connection.recv_bytes())
            if not isinstance(reply, dict):
                raise ValueError
        except (EOFError, OSError, TimeoutError, ValueError):
            # Too slow, crashed, or garbled: the file is the likely cause, and the worker is gone.
            self._stop()
            raise ParseError("corrupt_file") from None
        self._served += 1
        if self._served >= self._recycle_after:
            self._stop()
        return reply

    def _worker(self) -> Connection:
        if self._process is not None and self._process.is_alive() and self._connection is not None:
            return self._connection
        self._stop()
        mine, theirs = self._context.Pipe()
        process = self._context.Process(
            target=_serve, args=(theirs, self.memory_limit_mb, self._target), daemon=True
        )
        process.start()
        theirs.close()  # this side now belongs to the worker alone, so its exit is seen as EOF
        self._process, self._connection = process, mine
        try:
            if not mine.poll(self.timeout_seconds) or mine.recv_bytes() != _READY:
                raise OSError("the parser worker did not start")
        except (EOFError, OSError):
            self._stop()
            raise ParseError("internal_error") from None
        return mine

    def _stop(self) -> None:
        process, connection = self._process, self._connection
        self._process = self._connection = None
        self._served = 0
        if connection is not None:
            connection.close()
        if process is not None:
            if process.is_alive():
                process.kill()
            process.join(timeout=5)
            process.close()


@cache
def shared_sandbox(memory_limit_mb: int, timeout_seconds: float) -> ParserSandbox:
    """One sandbox per configuration for the whole process, closed when the process exits."""
    sandbox = ParserSandbox(memory_limit_mb=memory_limit_mb, timeout_seconds=timeout_seconds)
    atexit.register(sandbox.close)
    return sandbox
