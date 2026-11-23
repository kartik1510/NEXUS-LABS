"""Stage 1: resume bytes to text, with upload guards.

Untrusted input, so every check runs before any real parsing, in this order: total size,
magic bytes, then for DOCX the declared sizes inside the ZIP (zip-bomb guard) and for PDF a
bounded page count. The signature takes ``bytes`` only: the uploaded filename is never
available here, so it cannot be used for any file operation.

Errors are :class:`ParseError` carrying one of the stable API codes. Messages never contain
file content.
"""

from __future__ import annotations

import io
import itertools
import zipfile
from dataclasses import dataclass
from typing import Any, Literal

import pdfplumber
from docx.oxml.parser import parse_xml
from pdfminer.pdfpage import PDFPage

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 40
MAX_DOCX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024
MAX_DOCX_ENTRIES = 2000
MAX_TEXT_CHARS = 500_000
MAX_DOCX_XML_BYTES = 5 * 1024 * 1024  # word/document.xml alone: the one part that is parsed
MAX_DOCX_BLOCKS = 200_000  # paragraphs and table rows read before reading simply stops
PARSER_VERSION = "1"

_PDF_MAGIC = b"%PDF-"
_ZIP_MAGIC = b"PK\x03\x04"
_DOCX_MAIN_PART = "word/document.xml"


class ParseError(Exception):
    """An upload was rejected. ``code`` is one of the stable API error codes."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ParsedResume:
    text: str
    page_count: int | None
    kind: Literal["pdf", "docx"]


def detect_kind(data: bytes) -> Literal["pdf", "docx"]:
    """What the bytes claim to be, judged only by size and magic number (never by a name).

    Cheap and safe to run in the API process: it looks at the first few bytes and nothing else.
    """
    if len(data) > MAX_BYTES:
        raise ParseError("file_too_large")
    if data.startswith(_PDF_MAGIC):
        return "pdf"
    if data.startswith(_ZIP_MAGIC):
        return "docx"
    raise ParseError("unsupported_format")


def parse_resume(data: bytes) -> ParsedResume:
    """Extract text from a PDF or DOCX given as raw bytes, or raise :class:`ParseError`.

    Parses in this process. The API calls it through :class:`app.parsing.sandbox.ParserSandbox`,
    which runs it in a worker with a memory limit and a deadline.
    """
    kind = detect_kind(data)
    return _parse_pdf(data) if kind == "pdf" else _parse_docx(data)


def _parse_pdf(data: bytes) -> ParsedResume:
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            # Count lazily and stop at the limit: pdf.pages would build every page object.
            counted = sum(1 for _ in itertools.islice(PDFPage.create_pages(pdf.doc), MAX_PAGES + 1))
            if counted > MAX_PAGES:
                raise ParseError("too_many_pages")
            pages = pdf.pages
            text = "\n".join((page.extract_text() or "") for page in pages)
    except ParseError:
        raise
    except Exception as exc:  # pdfminer raises many types for damaged/encrypted files
        raise ParseError("corrupt_file") from exc
    if not text.strip():
        raise ParseError("no_text_layer")
    return ParsedResume(text=text[:MAX_TEXT_CHARS], page_count=len(pages), kind="pdf")


def _check_zip_bounds(archive: zipfile.ZipFile) -> None:
    infos = archive.infolist()
    if len(infos) > MAX_DOCX_ENTRIES:
        raise ParseError("corrupt_file")
    names = {info.filename for info in infos}
    if _DOCX_MAIN_PART not in names:
        raise ParseError("unsupported_format")
    # Declared sizes are enforced by zipfile while reading (extra bytes are never inflated and
    # a size/CRC mismatch raises), so bounding the declared total bounds the memory used.
    if sum(info.file_size for info in infos) > MAX_DOCX_UNCOMPRESSED_BYTES:
        raise ParseError("file_too_large")


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
# Formatting properties, tracked deletions and the VML copy of a text box (Word stores a text box
# twice, as mc:Choice and mc:Fallback) hold no text that should be read.
_SKIP = frozenset(
    _W + name
    for name in (
        "pPr",
        "rPr",
        "tblPr",
        "tblGrid",
        "trPr",
        "tcPr",
        "sectPr",
        "del",
        "moveFrom",
        "sdtPr",
        "sdtEndPr",
    )
) | {_MC + "Fallback"}


class _Full(Exception):
    """Reading stops: the text or block cap was reached."""


class _Lines:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.chars = 0
        self.blocks = 0

    def add(self, line: str) -> None:
        self.blocks += 1
        if self.blocks > MAX_DOCX_BLOCKS:
            raise _Full
        self.lines.append(line)
        self.chars += len(line) + 1
        if self.chars >= MAX_TEXT_CHARS:
            raise _Full


def _runs(element: Any, pieces: list[str], boxes: list[Any]) -> None:
    for child in element:
        tag = child.tag
        if not isinstance(tag, str) or tag in _SKIP:  # comments, processing instructions
            continue
        if tag == _W + "t":
            pieces.append(child.text or "")
        elif tag == _W + "tab":
            pieces.append("\t")
        elif tag in (_W + "br", _W + "cr"):
            pieces.append("\n")
        elif tag == _W + "noBreakHyphen":
            pieces.append("-")
        elif tag == _W + "txbxContent":
            boxes.append(child)  # its paragraphs are separate lines, read after this one
        else:
            _runs(child, pieces, boxes)


def _paragraph(paragraph: Any, out: _Lines) -> None:
    pieces: list[str] = []
    boxes: list[Any] = []
    _runs(paragraph, pieces, boxes)
    out.add("".join(pieces))
    for box in boxes:
        _blocks(box, out)


def _table(table: Any, out: _Lines) -> None:
    for row in table:
        if row.tag != _W + "tr":
            continue
        cells: list[str] = []
        for cell in row:
            if cell.tag != _W + "tc":
                continue
            first = len(out.lines)
            _blocks(cell, out)  # paragraphs, content controls and nested tables
            text = " ".join(line.strip() for line in out.lines[first:] if line.strip())
            del out.lines[first:]
            if text:
                cells.append(text)
        if cells:
            out.add(" | ".join(cells))


def _blocks(parent: Any, out: _Lines) -> None:
    for child in parent:
        tag = child.tag
        if not isinstance(tag, str) or tag in _SKIP:
            continue
        if tag == _W + "p":
            _paragraph(child, out)
        elif tag == _W + "tbl":
            _table(child, out)
        else:  # body, content controls, tracked-change and compatibility wrappers
            _blocks(child, out)


def _parse_docx(data: bytes) -> ParsedResume:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            _check_zip_bounds(archive)
            if archive.getinfo(_DOCX_MAIN_PART).file_size > MAX_DOCX_XML_BYTES:
                raise ParseError("file_too_large")
            xml = archive.read(_DOCX_MAIN_PART)
        root = parse_xml(xml)  # python-docx's parser: entities are never resolved
        if root.tag != _W + "document":
            raise ParseError("corrupt_file")
        out = _Lines()
        try:
            _blocks(root, out)
        except _Full:
            pass
        text = "\n".join(out.lines)
    except ParseError:
        raise
    except Exception as exc:  # BadZipFile, malformed XML, CRC mismatch, RecursionError
        raise ParseError("corrupt_file") from exc
    return ParsedResume(text=text[:MAX_TEXT_CHARS], page_count=None, kind="docx")
