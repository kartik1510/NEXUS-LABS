"""DOCX text extraction reads the XML itself, so content that python-docx's paragraph API skips
(content controls, text boxes, nested tables, tracked insertions) still reaches the matcher."""

from __future__ import annotations

import time

import pytest

import app.parsing.resume as resume
from app.parsing.resume import ParseError, parse_resume
from tests.files import make_docx_xml, make_zip, w_p


def text_of(body: str) -> str:
    return parse_resume(make_docx_xml(body)).text


def lines_of(body: str) -> list[str]:
    return [line for line in text_of(body).split("\n") if line.strip()]


def test_a_block_level_content_control_is_read() -> None:
    body = (
        "<w:sdt><w:sdtPr/><w:sdtContent>"
        + w_p("Skills: Python")
        + "</w:sdtContent></w:sdt>"
        + w_p("After")
    )

    assert lines_of(body) == ["Skills: Python", "After"]


def test_an_inline_content_control_is_read_inside_its_paragraph() -> None:
    body = (
        "<w:p><w:r><w:t>Tools: </w:t></w:r><w:sdt><w:sdtContent>"
        "<w:r><w:t>Docker</w:t></w:r></w:sdtContent></w:sdt></w:p>"
    )

    assert lines_of(body) == ["Tools: Docker"]


def test_a_text_box_is_read_once_although_word_stores_it_twice() -> None:
    box = "<w:txbxContent>" + w_p("Sidebar: Kubernetes") + "</w:txbxContent>"
    body = (
        "<w:p><w:r><mc:AlternateContent>"
        f"<mc:Choice Requires='wps'><w:drawing><wps:txbx>{box}</wps:txbx></w:drawing></mc:Choice>"
        f"<mc:Fallback><w:pict><v:textbox xmlns:v='urn:v'>{box}</v:textbox></w:pict></mc:Fallback>"
        "</mc:AlternateContent></w:r></w:p>" + w_p("Main text")
    )

    found = lines_of(body)

    assert found.count("Sidebar: Kubernetes") == 1
    assert "Main text" in found


def test_a_legacy_text_box_without_alternate_content_is_read() -> None:
    body = (
        "<w:p><w:r><w:pict><v:textbox xmlns:v='urn:v'><w:txbxContent>"
        + w_p("Legacy box: Git")
        + "</w:txbxContent></v:textbox></w:pict></w:r></w:p>"
    )

    assert lines_of(body) == ["Legacy box: Git"]


def test_a_table_nested_in_a_cell_is_read() -> None:
    inner = (
        "<w:tbl><w:tr><w:tc>"
        + w_p("Inner")
        + "</w:tc><w:tc>"
        + w_p("Terraform")
        + "</w:tc></w:tr></w:tbl>"
    )
    body = "<w:tbl><w:tr><w:tc>" + w_p("Outer") + inner + "<w:p/></w:tc></w:tr></w:tbl>"

    text = text_of(body)

    assert "Terraform" in text
    assert text.index("Outer") < text.index("Inner")


def test_a_table_row_is_one_line_with_cells_joined() -> None:
    body = (
        "<w:tbl><w:tr><w:tc>"
        + w_p("Languages")
        + "</w:tc><w:tc>"
        + w_p("Python, Go")
        + "</w:tc></w:tr></w:tbl>"
    )

    assert lines_of(body) == ["Languages | Python, Go"]


def test_tracked_insertions_are_read_and_tracked_deletions_are_not() -> None:
    body = (
        "<w:p><w:r><w:t>Uses </w:t></w:r>"
        "<w:ins><w:r><w:t>Kubernetes</w:t></w:r></w:ins>"
        "<w:del><w:r><w:delText>Fortran</w:delText></w:r></w:del></w:p>"
    )

    assert lines_of(body) == ["Uses Kubernetes"]


def test_tabs_and_breaks_separate_words() -> None:
    body = "<w:p><w:r><w:t>Python</w:t><w:tab/><w:t>SQL</w:t><w:br/><w:t>Git</w:t></w:r></w:p>"

    assert text_of(body).replace("\t", " ").split() == ["Python", "SQL", "Git"]


def test_paragraph_properties_and_run_properties_are_not_text() -> None:
    body = (
        "<w:p><w:pPr><w:pStyle w:val='Heading1'/></w:pPr>"
        "<w:r><w:rPr><w:b/></w:rPr><w:t>Heading</w:t></w:r></w:p>"
    )

    assert lines_of(body) == ["Heading"]


def test_reading_stops_at_the_text_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(resume, "MAX_TEXT_CHARS", 100)

    parsed = parse_resume(make_docx_xml("".join(w_p("x" * 40) for _ in range(500))))

    assert len(parsed.text) == 100


def test_reading_stops_at_the_block_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(resume, "MAX_DOCX_BLOCKS", 50)
    body = "".join(w_p(f"line{i}") for i in range(200))

    lines = lines_of(body)

    assert lines[0] == "line0"
    assert len(lines) <= 50
    assert "line199" not in lines


def test_an_oversized_document_part_is_rejected_by_its_declared_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(resume, "MAX_DOCX_XML_BYTES", 5_000)

    with pytest.raises(ParseError) as excinfo:
        parse_resume(make_docx_xml(w_p("y" * 20_000)))

    assert excinfo.value.code == "file_too_large"


def test_entity_expansion_is_not_performed() -> None:
    entities = "".join(
        f'<!ENTITY e{i} "{f"&e{i - 1};" * 10 if i else "AAAAAAAAAA"}">' for i in range(10)
    )
    data = make_docx_xml(w_p("&e9;"), doctype=f"<!DOCTYPE d [{entities}]>")

    started = time.perf_counter()
    try:
        text = parse_resume(data).text
    except ParseError as exc:
        assert exc.code == "corrupt_file"
        text = ""

    assert len(text) < 1_000  # ten nested levels of ten would expand to 10**10 characters
    assert time.perf_counter() - started < 2.0


def test_malformed_xml_is_corrupt() -> None:
    data = make_zip({"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<w:document><w:p>"})

    with pytest.raises(ParseError) as excinfo:
        parse_resume(data)

    assert excinfo.value.code == "corrupt_file"


def test_a_document_part_that_is_not_a_word_document_is_corrupt() -> None:
    data = make_zip(
        {"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<html><p>hi</p></html>"}
    )

    with pytest.raises(ParseError) as excinfo:
        parse_resume(data)

    assert excinfo.value.code == "corrupt_file"
