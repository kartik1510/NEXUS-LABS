"""Logging that cannot leak resume text.

``SensitiveKeyFilter`` replaces the values of ``resume`` and ``payload`` keys (any case, any
nesting) in ``extra=`` fields, dict messages and dict log arguments, and truncates very long
messages. It must sit on the *handler* (a logger-level filter only sees that logger's own
records, and ``extra=`` fields are attached after any record factory runs), which is what
``configure_logging`` does. Code must still never put raw resume text into a message string:
a filter cannot know a free-form string is a resume. Tests in ``tests/api`` enforce that for
the real request path, including at DEBUG level.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any, TextIO

REDACTED = "[redacted]"
SENSITIVE_KEYS = frozenset({"resume", "payload"})
MAX_LOG_MESSAGE_CHARS = 2000
_MAX_DEPTH = 6
_HANDLER_NAME = "skillbridge-safe-handler"
# Libraries that see the resume. pdfminer logs raw content-stream text at DEBUG, so they are
# pinned to WARNING whatever level the application runs at.
_PARSER_LOGGERS = ("pdfminer", "pdfplumber", "docx", "PIL", "multipart", "python_multipart")


def _is_sensitive(key: object) -> bool:
    return isinstance(key, str) and key.lower() in SENSITIVE_KEYS


def redact(value: Any, _depth: int = 0) -> Any:
    """A copy of ``value`` with sensitive keys' values replaced; the original is untouched."""
    if _depth > _MAX_DEPTH:
        return REDACTED
    if isinstance(value, Mapping):
        return {
            key: REDACTED if _is_sensitive(key) else redact(item, _depth + 1)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item, _depth + 1) for item in value]
    if isinstance(value, tuple):
        return tuple(redact(item, _depth + 1) for item in value)
    return value


class SensitiveKeyFilter(logging.Filter):
    """Redacts sensitive keys on a record in place, then bounds the message length."""

    def filter(self, record: logging.LogRecord) -> bool:
        for key in tuple(record.__dict__):
            if _is_sensitive(key):
                record.__dict__[key] = REDACTED
        if isinstance(record.msg, Mapping | list | tuple):
            record.msg = redact(record.msg)
        if isinstance(record.args, Mapping):
            record.args = redact(record.args)
        elif record.args:
            record.args = tuple(redact(arg) for arg in record.args)
        try:
            message = record.getMessage()
        except (TypeError, ValueError):
            return True  # a malformed format string is the caller's bug, not ours to hide
        if len(message) > MAX_LOG_MESSAGE_CHARS:
            record.msg = message[:MAX_LOG_MESSAGE_CHARS] + "...[truncated]"
            record.args = ()
        return True


def configure_logging(level: str = "INFO", stream: TextIO | None = None) -> logging.Handler:
    """Install the safe root handler (replacing a previous one) and return it."""
    name = level.upper()
    if name not in logging.getLevelNamesMapping():
        raise ValueError(f"unknown log level: {level!r}")
    root = logging.getLogger()
    for existing in list(root.handlers):
        if existing.get_name() == _HANDLER_NAME:
            root.removeHandler(existing)
    handler = logging.StreamHandler(stream)
    handler.set_name(_HANDLER_NAME)
    handler.addFilter(SensitiveKeyFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root.addHandler(handler)
    root.setLevel(name)
    for logger_name in _PARSER_LOGGERS:
        logging.getLogger(logger_name).setLevel(logging.WARNING)
    return handler
