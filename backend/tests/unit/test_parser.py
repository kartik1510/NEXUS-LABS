"""Stage 1: parse_resume() with upload guards (magic bytes, size, pages, zip bombs)."""

import inspect
import time

import pytest

from app.parsing.resume import (
    MAX_BYTES,
    MAX_PAGES,
    MAX_TEXT_CHARS,
    ParseError,
    parse_resume,
)
from tests.files import (
    PNG_HEADER,
    make_blank_pdf,
    make_docx,
    make_pdf,
    make_zip,
    make_zip_bomb_docx,
)


def error_code(data: bytes) -> str:
    with pytest.raises(ParseError) as excinfo:
        parse_resume(data)
    return excinfo.value.code


def test_text_pdf_is_parsed() -> None:
    parsed = parse_resume(make_pdf(["Skills: Python, SQL and Docker", "Page two: Git"]))

    assert parsed.kind == "pdf"
    assert parsed.page_count == 2
    assert "Python, SQL and Docker" in parsed.text
    assert "Git" in parsed.text


def test_docx_paragraphs_and_tables_are_parsed_in_order() -> None:
    data = make_docx(["Summary line"], table=[["Skills", "Python | SQL"], ["Tools", "Docker"]])
    parsed = parse_resume(data)

    assert parsed.kind == "docx"
    assert parsed.page_count is None
    assert parsed.text.index("Summary line") < parsed.text.index("Python")
    assert "Docker" in parsed.text


def test_docx_with_no_text_returns_empty_text_not_an_error() -> None:
    parsed = parse_resume(make_docx([]))

    assert parsed.kind == "docx"
    assert parsed.text.strip() == ""


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"hello world",
        PNG_HEADER,
        b"%PD",
        b"  %PDF-1.4 leading whitespace is not a magic number",
        make_zip({"not-word/readme.txt": b"hi"}),  # a valid ZIP that is not a DOCX
    ],
)
def test_unsupported_formats(data: bytes) -> None:
    assert error_code(data) == "unsupported_format"


def test_file_over_10_mb_is_rejected_before_parsing() -> None:
    assert error_code(b"%PDF-" + b"0" * MAX_BYTES) == "file_too_large"


def test_a_file_of_exactly_the_limit_is_judged_on_content_not_size() -> None:
    assert error_code(b"x" * MAX_BYTES) == "unsupported_format"


def test_more_than_40_pages_is_rejected() -> None:
    assert error_code(make_pdf(["x"] * (MAX_PAGES + 1))) == "too_many_pages"


def test_exactly_40_pages_is_accepted() -> None:
    parsed = parse_resume(make_pdf(["page"] * MAX_PAGES))

    assert parsed.page_count == MAX_PAGES


def test_pdf_without_a_text_layer_is_a_domain_error() -> None:
    assert error_code(make_blank_pdf(2)) == "no_text_layer"


def test_truncated_or_garbage_pdf_is_corrupt() -> None:
    good = make_pdf(["Skills: Python"])

    assert error_code(b"%PDF-1.4\n" + b"garbage" * 50) == "corrupt_file"
    assert error_code(good[: len(good) // 2]) == "corrupt_file"


def test_password_protected_pdf_is_reported_as_corrupt_file() -> None:
    assert error_code(make_pdf(["secret"], password="hunter2")) == "corrupt_file"


def test_broken_zip_is_corrupt() -> None:
    assert error_code(b"PK\x03\x04" + b"not really a zip" * 20) == "corrupt_file"


def test_docx_named_content_that_is_really_a_pdf_parses_by_its_bytes() -> None:
    # The parser only ever sees bytes: a PDF parses as a PDF whatever it was called.
    assert parse_resume(make_pdf(["Python"])).kind == "pdf"


def test_zip_bomb_docx_is_rejected_quickly_without_inflating() -> None:
    bomb = make_zip_bomb_docx(uncompressed_mb=25)

    started = time.perf_counter()
    code = error_code(bomb)

    assert len(bomb) < 200_000  # tiny on the wire, huge when inflated
    assert code == "file_too_large"
    assert time.perf_counter() - started < 1.0


def test_zip_bomb_spread_across_many_members_is_rejected() -> None:
    assert error_code(make_zip_bomb_docx(uncompressed_mb=25, members=5)) == "file_too_large"


def test_zip_with_absurd_member_count_is_rejected() -> None:
    entries = {f"word/f{i}.xml": b"" for i in range(2001)}
    entries["word/document.xml"] = b"<w:document/>"

    assert error_code(make_zip(entries)) == "corrupt_file"


def test_parsed_text_is_capped() -> None:
    parsed = parse_resume(make_docx(["a" * (MAX_TEXT_CHARS + 10_000)]))

    assert len(parsed.text) == MAX_TEXT_CHARS


def test_signature_has_no_filename() -> None:
    """The uploaded filename must never reach the parser, so it cannot be used for I/O."""
    assert list(inspect.signature(parse_resume).parameters) == ["data"]


def test_parse_error_carries_a_code_and_no_content() -> None:
    with pytest.raises(ParseError) as excinfo:
        parse_resume(b"CONFIDENTIAL-CANARY is not a supported file")

    assert excinfo.value.code == "unsupported_format"
    assert "CONFIDENTIAL-CANARY" not in str(excinfo.value)
