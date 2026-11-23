"""Stage 2: keyword skill extraction with aliases, longest match and negation cues.

``SkillMatcher.extract`` expects text that has already been through ``normalize``. Each
skill gets one compiled regex built from its name and aliases. Candidate matches from all
skills are resolved longest-first without overlaps (so ``JavaScript`` beats ``Java`` and a
negated ``Docker Compose`` does not leak a ``Docker`` hit), negated mentions are dropped,
and the first remaining mention per skill becomes the hit.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from dataclasses import dataclass

from app.ml.catalog import Skill
from app.ml.normalize import sentence_spans

MAX_SNIPPET_CHARS = 240
NEGATION_CUES = frozenset({"no", "not", "without", "lack", "never"})
NEGATION_WINDOW_TOKENS = 6
# Looking back at most this many characters bounds the work on punctuation-free text.
_NEGATION_LOOKBACK_CHARS = 256

_APOSTROPHES = "'" + chr(0x2019)
_TOKEN = re.compile(rf"\w+(?:[{_APOSTROPHES}]\w+)*")
_SEPARATORS = re.compile(r"[\s/\-]+")
# Spaces, hyphens and slashes inside a skill name are interchangeable: "CI/CD" = "ci-cd".
# Bounded: a run of 600 hyphens must not stand in for the space in "scikit learn".
_SEPARATOR_CLASS = r"[\s/\-]{1,4}"


@dataclass(frozen=True)
class SkillHit:
    """One matched skill. ``start``/``end`` index the normalised text; the snippet is the
    sentence (hard-capped at ``MAX_SNIPPET_CHARS``) that contains the match."""

    skill_id: str
    start: int
    end: int
    snippet: str
    snippet_start: int


def _form_regex(form: str) -> str:
    parts = [re.escape(part) for part in _SEPARATORS.split(form.strip()) if part]
    return _SEPARATOR_CLASS.join(parts)


def _compile(skill: Skill) -> re.Pattern[str] | None:
    forms = {f.strip() for f in (skill.name, *skill.aliases) if len(f.strip()) >= 2}
    if not forms:
        return None
    if skill.case_sensitive:
        # English-word names match only as written ("React"), but an ALL-CAPS list ("REACT,
        # PANDAS, EXCEL") is unambiguous: nobody writes the verb in capitals mid-sentence.
        forms |= {form.upper() for form in forms}
    alternatives = "|".join(_form_regex(f) for f in sorted(forms, key=len, reverse=True))
    flags = 0 if skill.case_sensitive else re.IGNORECASE
    # Word boundaries that still allow C++, C#, Node.js and scikit-learn.
    # "+" is allowed around a name so "Python+Django" yields both skills; "C++" still works
    # because the plus signs are part of that name's own form.
    return re.compile(rf"(?<![\w#.])(?:{alternatives})(?![\w#])", flags)


def _resolve_overlaps(
    candidates: list[tuple[int, int, str]],
) -> list[tuple[int, int, str]]:
    """Keep the longest candidates first; drop any that overlap one already kept."""
    starts: list[int] = []
    ends: list[int] = []
    kept: list[tuple[int, int, str]] = []
    for start, end, skill_id in sorted(candidates, key=lambda c: (-(c[1] - c[0]), c[0])):
        index = bisect_left(starts, start)
        if index > 0 and ends[index - 1] > start:
            continue
        if index < len(starts) and starts[index] < end:
            continue
        starts.insert(index, start)
        ends.insert(index, end)
        kept.insert(index, (start, end, skill_id))
    return kept


def _is_negated(text: str, sentence_start: int, match_start: int) -> bool:
    window_start = max(sentence_start, match_start - _NEGATION_LOOKBACK_CHARS)
    tokens = _TOKEN.findall(text[window_start:match_start].lower())
    return any(token in NEGATION_CUES for token in tokens[-NEGATION_WINDOW_TOKENS:])


def _bounded_snippet(
    text: str, match: tuple[int, int], sentence: tuple[int, int]
) -> tuple[str, int]:
    start, end = match
    low, high = sentence
    # The sentence can end inside a name that wraps across lines ("continuous" / "integration"):
    # the snippet must always contain the whole match, so offsets never point past it.
    low, high = min(low, start), max(high, end)
    while low < start and text[low].isspace():
        low += 1
    while high > end and text[high - 1].isspace():
        high -= 1
    if high - low > MAX_SNIPPET_CHARS:
        budget = max(MAX_SNIPPET_CHARS - (end - start), 0)
        window_start = min(start - budget // 2, high - MAX_SNIPPET_CHARS)
        low = max(window_start, low)
        high = min(high, low + MAX_SNIPPET_CHARS)
    return text[low:high], low


class SkillMatcher:
    """Compiles the taxonomy once; ``extract`` is then safe to call per resume."""

    def __init__(self, skills: Iterable[Skill]) -> None:
        self._patterns: list[tuple[str, re.Pattern[str]]] = []
        for skill in skills:
            pattern = _compile(skill)
            if pattern is not None:
                self._patterns.append((skill.id, pattern))

    def extract(self, text: str) -> dict[str, SkillHit]:
        """Return one hit per skill, keyed by skill id, for already-normalised ``text``."""
        if not text.strip():
            return {}
        candidates = [
            (m.start(), m.end(), skill_id)
            for skill_id, pattern in self._patterns
            for m in pattern.finditer(text)
        ]
        spans = sentence_spans(text)
        span_starts = [start for start, _ in spans]
        hits: dict[str, SkillHit] = {}
        for start, end, skill_id in sorted(_resolve_overlaps(candidates)):
            if skill_id in hits:
                continue
            sentence = spans[max(bisect_right(span_starts, start) - 1, 0)]
            if _is_negated(text, sentence[0], start):
                continue
            snippet, snippet_start = _bounded_snippet(text, (start, end), sentence)
            hits[skill_id] = SkillHit(skill_id, start, end, snippet, snippet_start)
        return hits
