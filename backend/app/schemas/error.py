"""Error body shared by every failing response."""

from __future__ import annotations

from pydantic import BaseModel


class ErrorOut(BaseModel):
    """``{code, message}``. The message never contains resume text."""

    code: str
    message: str
