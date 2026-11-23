"""normalize(): Unicode NFKC, dash/slash unification, control-character stripping.

Special characters are built with ``chr(0x....)`` so the test source has no invisible text.
"""

import pytest

from app.ml.normalize import normalize, sentence_span, sentence_spans

ZWSP = chr(0x200B)  # zero-width space
SOFT_HYPHEN = chr(0x00AD)
BOM = chr(0xFEFF)
BULLET = chr(0x2022)
SMALL_SQUARE = chr(0x25AA)


def fullwidth(word: str) -> str:
    """Full-width (compatibility) forms of ASCII letters, which NFKC folds back."""
    return "".join(chr(ord(c) + 0xFEE0) if c.isascii() and c.isalpha() else c for c in word)


def test_nfkc_folds_fullwidth_letters() -> None:
    assert normalize(fullwidth("Python")) == "Python"


@pytest.mark.parametrize(
    "dash", [chr(c) for c in (0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2212)]
)
def test_dash_variants_become_hyphen(dash: str) -> None:
    assert normalize(f"scikit{dash}learn") == "scikit-learn"


@pytest.mark.parametrize("slash", [chr(c) for c in (0x2044, 0x2215, 0xFF0F)])
def test_slash_variants_become_slash(slash: str) -> None:
    assert normalize(f"CI{slash}CD") == "CI/CD"


def test_nul_and_control_characters_removed_but_newlines_kept() -> None:
    assert normalize("Pyt\x00hon\x07 and\nSQL") == "Python and\nSQL"


def test_zero_width_and_soft_hyphen_removed() -> None:
    assert normalize(f"Dock{ZWSP}er, Pyth{SOFT_HYPHEN}on{BOM}") == "Docker, Python"


def test_line_endings_unified_and_spaces_collapsed() -> None:
    assert normalize("a   b\t\tc\r\nd\re") == "a b c\nd\ne"


def test_case_is_preserved() -> None:
    assert normalize("PyThon & JavaScript") == "PyThon & JavaScript"


@pytest.mark.parametrize(
    "text",
    [fullwidth("Docker"), f"a{chr(0x2013)}b{chr(0x2044)}c", "  x \x00 y  ", "plain text"],
)
def test_normalize_is_idempotent(text: str) -> None:
    once = normalize(text)
    assert normalize(once) == once


def test_sentence_spans_split_on_punctuation_newlines_and_bullets() -> None:
    text = f"Built APIs. Used Docker; wrote tests\n{BULLET} Led a team{SMALL_SQUARE} Shipped it"
    pieces = [text[s:e].strip() for s, e in sentence_spans(text)]

    assert pieces == ["Built APIs.", "Used Docker", "wrote tests", "", "Led a team", "Shipped it"]


def test_period_inside_names_and_versions_is_not_a_boundary() -> None:
    text = "Used Node.js and Python 3.11 daily. Next sentence"
    first = text[slice(*sentence_span(text, text.index("Node.js")))]

    assert first.strip() == "Used Node.js and Python 3.11 daily."


def test_sentence_span_of_position_matches_spans() -> None:
    text = "One. Two. Three"
    start, end = sentence_span(text, text.index("Two"))

    assert text[start:end].strip() == "Two."


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Python\x0cDocker", "Python\nDocker"),  # form feed: a page break
        ("Python\x0bDocker", "Python\nDocker"),  # vertical tab
        (f"Python{chr(0x85)}Docker", "Python\nDocker"),  # NEL
        ("Python\x1fDocker", "Python Docker"),  # unit separator
        ("Python\x1cDocker", "Python Docker"),
    ],
)
def test_control_characters_that_separate_words_become_separators(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


def test_a_line_break_inside_a_sentence_is_not_a_boundary() -> None:
    text = "I have never\nworked with Docker.\nNext line"

    pieces = [text[s:e].strip() for s, e in sentence_spans(text)]

    assert pieces == ["I have never\nworked with Docker.", "Next line"]


@pytest.mark.parametrize(
    "text",
    [
        "Skills:\npython, sql",
        "Built APIs.\nused Docker",
        "A;\nb",
        "Line one\nLine Two",
        "One\n\ntwo",
    ],
)
def test_other_line_breaks_stay_boundaries(text: str) -> None:
    assert len(sentence_spans(text)) >= 2


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("(cid:127) Built REST APIs", " Built REST APIs"),  # a bullet the PDF font could not map
        ("Python(cid:9)SQL", "Python SQL"),
        ("no placeholders here", "no placeholders here"),
        ("(cid:abc) is not a placeholder", "(cid:abc) is not a placeholder"),
    ],
)
def test_pdf_glyph_placeholders_are_removed_from_the_text(raw: str, expected: str) -> None:
    assert normalize(raw) == expected
