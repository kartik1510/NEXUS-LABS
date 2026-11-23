"""Stable error codes the frontend can switch on.

Every API error body is ``{"code": ..., "message": ...}`` and never contains resume text.
"""

from __future__ import annotations

from typing import Final

STATUS_BY_CODE: Final[dict[str, int]] = {
    "unsupported_format": 415,
    "file_too_large": 413,
    "too_many_pages": 422,
    "no_text_layer": 422,
    "corrupt_file": 422,
    "unknown_job": 404,
    "model_unavailable": 503,
    "not_found": 404,
    "expired": 410,
}

# Transport-level codes, kept apart from the nine domain codes above: a malformed request,
# an unexpected failure, and a service whose curated data could not be loaded.
TRANSPORT_STATUS: Final[dict[str, int]] = {
    "invalid_request": 422,
    "internal_error": 500,
    "not_ready": 503,
    # Accounts (Phase D, behind ENABLE_AUTH): the session is missing or wrong, the action is
    # not allowed, and the username is already taken.
    "unauthorized": 401,
    "forbidden": 403,
    "conflict": 409,
    # Too many sign-in or registration attempts in a short time.
    "too_many_attempts": 429,
}

DEFAULT_MESSAGES: Final[dict[str, str]] = {
    "unsupported_format": "Only PDF and DOCX resumes are supported.",
    "file_too_large": "The file is too large. The limit is 10 MB.",
    "too_many_pages": "The PDF has too many pages. The limit is 40 pages.",
    "no_text_layer": "This PDF has no selectable text. Export a text version and try again.",
    "corrupt_file": "The file could not be read. It may be damaged or password-protected.",
    "unknown_job": "That role does not exist.",
    "model_unavailable": "The semantic matching model could not be loaded. Please try again later.",
    "not_found": "That analysis does not exist.",
    "expired": "That analysis has expired and was deleted.",
}

_TRANSPORT_MESSAGES: Final[dict[str, str]] = {
    "invalid_request": "The request is missing a field or has an invalid one.",
    "internal_error": "Something went wrong on our side. Please try again.",
    "not_ready": "The service is not ready: its curated data could not be loaded.",
    "unauthorized": "Please sign in to do that.",
    "forbidden": "You are not allowed to do that.",
    "conflict": "That name is already taken.",
    "too_many_attempts": "Too many attempts. Wait a few minutes and try again.",
}


class AppError(Exception):
    """A domain error with a stable ``code`` and the HTTP status that goes with it."""

    def __init__(self, code: str, message: str | None = None, *, status_code: int | None = None):
        if code not in STATUS_BY_CODE and code not in TRANSPORT_STATUS:
            raise ValueError(f"unknown error code: {code!r}")
        self.code = code
        self.message = message or DEFAULT_MESSAGES.get(code) or _TRANSPORT_MESSAGES[code]
        self.status_code = status_code or STATUS_BY_CODE.get(code) or TRANSPORT_STATUS[code]
        super().__init__(self.message)


class ModelUnavailable(Exception):
    """The embedding model could not be loaded or run (hybrid mode only).

    Deliberately not an :class:`AppError`: the ml layer raises it and the service maps it to the
    ``model_unavailable`` API error, so the ml layer stays free of HTTP concerns.
    """
