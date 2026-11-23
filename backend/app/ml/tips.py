"""Stage 4b: rule-based resume tips.

These checks need the resume text, and the text is never stored, so the tips are computed once,
while the resume is in hand, and returned with that result only. A later reload of the same
result has no tips to show.

Every rule is a plain check on the text: no model, no judgement. Pure functions, no I/O.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MIN_WORDS = 150
MAX_WORDS = 1200
MAX_HEADING_CHARS = 60

_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"\+?\d[\d\s().\-]{7,}\d")
_BULLET = re.compile(r"^\s*[-*•‣▪◦·–—]\s+")
_HEADING = re.compile(
    r"\b(skills?|tech(?:nical)?\s+stack|competenc\w*|expertise)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Tip:
    """One piece of advice: a stable ``code`` for the UI to switch on, and the text to show."""

    code: str
    message: str


def resume_tips(text: str) -> list[Tip]:
    """The tips for this resume, in a fixed order."""
    if not text.strip():
        return [_too_short(0)]

    tips: list[Tip] = []
    words = len(text.split())

    if words < MIN_WORDS:
        tips.append(_too_short(words))
    elif words > MAX_WORDS:
        tips.append(_too_long(words))

    if not _has_skills_heading(text):
        tips.append(
            Tip(
                "missing_skills_section",
                "There is no skills heading. Add a short list of the tools and technologies you "
                "have actually used, so the matcher can find them.",
            )
        )

    if _bullets_without_numbers(text):
        tips.append(
            Tip(
                "no_measurable_bullets",
                "None of your bullet points contain a number. Add results: how much you cut, "
                "how many people, how fast, how reliable.",
            )
        )

    if not _has_contact(text):
        tips.append(
            Tip(
                "missing_contact",
                "There is no email address or phone number in the resume. Add one so a reviewer "
                "can reach you.",
            )
        )

    return tips


def _too_short(words: int) -> Tip:
    return Tip(
        "too_short",
        f"This resume is only {words} words. Most role descriptions expect at least {MIN_WORDS}, "
        "so there is not much for the matcher to work with.",
    )


def _too_long(words: int) -> Tip:
    return Tip(
        "too_long",
        f"This resume is {words} words. Long resumes are hard to scan; aim for under "
        f"{MAX_WORDS} and keep the most relevant work first.",
    )


def _has_skills_heading(text: str) -> bool:
    """A short line that reads like a section heading and names the skills."""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or len(stripped) > MAX_HEADING_CHARS:
            continue
        if _HEADING.search(stripped):
            return True
    return False


def _bullets_without_numbers(text: str) -> bool:
    """True when the resume has bullet lines but none of them carries a number."""
    bullets = [line for line in text.splitlines() if _BULLET.match(line)]
    if not bullets:
        return False
    return not any(any(character.isdigit() for character in line) for line in bullets)


def _has_contact(text: str) -> bool:
    return bool(_EMAIL.search(text) or _PHONE.search(text))
