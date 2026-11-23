"""Text normalisation and sentence splitting for the skill extractor.

Pure functions, no I/O. ``normalize`` keeps case and newlines (matching is done with
``re.IGNORECASE`` instead), so offsets index the normalised text and snippets stay readable.

Special characters are written as numeric code points (``chr``) rather than literals so the
source stays readable and no invisible characters hide in it.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right

# Dashes and minus signs that NFKC leaves alone (hyphen, non-breaking hyphen via NFKC, figure
# dash, en/em dash, horizontal bar, minus sign, small/full-width hyphens) -> ASCII hyphen-minus.
_DASH_CODEPOINTS = (0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2212, 0xFE58, 0xFE63, 0xFF0D)
# Slash look-alikes that NFKC leaves alone (fraction slash, division slash, full-width slash).
_SLASH_CODEPOINTS = (0x2044, 0x2215, 0xFF0F)
_TRANSLATE = {**dict.fromkeys(_DASH_CODEPOINTS, "-"), **dict.fromkeys(_SLASH_CODEPOINTS, "/")}

# Control, format (zero-width, soft hyphen, bidi marks), surrogate, private-use, unassigned.
_DROP_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn"})
_LINE_SEPARATORS = frozenset({"Zl", "Zp"})
_SPACES = re.compile(r"[ \t]+")
# PDF text extraction writes "(cid:127)" for a glyph whose font has no mapping, most often a bullet.
# It is not resume text, and it would show up in the evidence snippet, so it is a separator.
_GLYPH_PLACEHOLDER = re.compile(r"\(cid:\d{1,5}\)")
# Control characters that separate words rather than being noise: vertical tab, form feed (a page
# break) and NEL end a line; the four file/group/record/unit separators act as spaces.
_LINE_BREAKS = frozenset({"\x0b", "\x0c", chr(0x85)})
_SEPARATORS = frozenset({"\x1c", "\x1d", "\x1e", "\x1f"})

# Bullet glyphs that start a new item: bullet, small/large black squares and circles, triangles.
_BULLETS = "".join(map(chr, (0x2022, 0x25AA, 0x25CF, 0x25E6, 0x2023, 0x25B8, 0x25BA, 0x25A0)))

# A sentence ends at ". " / "! " / "? " (so Node.js and 3.11 are safe), at ";", at a newline,
# and at bullet glyphs.
_BOUNDARY = re.compile(rf"(?<=[.!?])[ \n]+|[;\n{_BULLETS}]")


def normalize(text: str) -> str:
    """NFKC-fold, unify dash/slash variants, drop control characters, collapse spaces."""
    text = _GLYPH_PLACEHOLDER.sub(" ", unicodedata.normalize("NFKC", text))
    text = text.replace("\r\n", "\n").replace("\r", "\n").translate(_TRANSLATE)
    kept: list[str] = []
    for char in text:
        if char == "\n":
            kept.append(char)
        elif char in _LINE_BREAKS:
            kept.append("\n")
        elif char == "\t" or char in _SEPARATORS:
            kept.append(" ")
        else:
            category = unicodedata.category(char)
            if category in _LINE_SEPARATORS:
                kept.append("\n")
            elif category in _DROP_CATEGORIES:
                continue
            elif category == "Zs":
                kept.append(" ")
            else:
                kept.append(char)
    return _SPACES.sub(" ", "".join(kept))


def _is_soft_wrap(text: str, match: re.Match[str]) -> bool:
    """A lone line break in the middle of a sentence (PDF text wraps at the page edge).

    It is not a boundary when the line before does not end a sentence or clause and the line
    after continues in lower case: ``never`` / ``worked with Docker`` is one sentence.
    """
    if match.group() != "\n" or match.start() == 0:
        return False
    if text[match.start() - 1] in ".!?;:" or text[match.start() - 1].isspace():
        return False
    after = match.end()
    while after < len(text) and text[after] == " ":
        after += 1
    return after < len(text) and text[after].islower()


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Contiguous (start, end) spans of sentences/bullets; boundary characters are excluded."""
    spans: list[tuple[int, int]] = []
    previous_end = 0
    for match in _BOUNDARY.finditer(text):
        if _is_soft_wrap(text, match):
            continue
        spans.append((previous_end, match.start()))
        previous_end = match.end()
    spans.append((previous_end, len(text)))
    return spans


def sentence_span(text: str, pos: int) -> tuple[int, int]:
    """The span of the sentence or bullet containing character position ``pos``."""
    spans = sentence_spans(text)
    index = bisect_right([start for start, _ in spans], pos) - 1
    return spans[max(index, 0)]
