"""Builders for synthetic resume files, so no binary fixtures are committed.

Everything here is generated in memory from plain text (synthetic data only).
"""

from __future__ import annotations

import io
import textwrap
import zipfile
import zlib
from collections.abc import Sequence

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

PNG_HEADER = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def make_pdf(pages: Sequence[str], *, password: str | None = None) -> bytes:
    """A text PDF, one string per page. Keep each page short: long text flows to extra pages."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, encrypt=password)
    for page_text in pages:
        y = 800.0
        for line in page_text.splitlines() or [""]:
            for chunk in textwrap.wrap(line, 90) or [""]:
                if y < 60:
                    pdf.showPage()
                    y = 800.0
                pdf.drawString(50, y, chunk)
                y -= 14
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_blank_pdf(page_count: int = 1) -> bytes:
    """A PDF whose pages draw only shapes: no selectable text, like a scanned resume."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    for _ in range(page_count):
        pdf.rect(50, 50, 200, 200, fill=1)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_docx(
    paragraphs: Sequence[str] = (), table: Sequence[Sequence[str]] | None = None
) -> bytes:
    """A DOCX with the given paragraphs followed by an optional table of cell strings."""
    document = Document()
    for text in paragraphs:
        document.add_paragraph(text)
    if table:
        grid = document.add_table(rows=len(table), cols=max(len(row) for row in table))
        for r, row in enumerate(table):
            for c, cell in enumerate(row):
                grid.cell(r, c).text = cell
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_zip(entries: dict[str, bytes]) -> bytes:
    """A deflate-compressed ZIP of the given entries."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, payload in entries.items():
            archive.writestr(name, payload)
    return buffer.getvalue()


def make_zip_bomb_docx(uncompressed_mb: int = 25, *, members: int = 1) -> bytes:
    """A small DOCX-shaped ZIP whose members inflate to ``uncompressed_mb`` MB in total."""
    per_member = (uncompressed_mb * 1024 * 1024) // members
    entries: dict[str, bytes] = {
        "[Content_Types].xml": b"<Types/>",
        "word/document.xml": b"<w:document>" + b"0" * per_member,
    }
    for index in range(1, members):
        entries[f"word/part{index}.xml"] = b"0" * per_member
    return make_zip(entries)


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
WPS_NS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"


def make_docx_xml(body: str, *, doctype: str = "") -> bytes:
    """A minimal DOCX whose ``word/document.xml`` body is exactly ``body`` (raw WordprocessingML).

    For constructs python-docx cannot author: content controls, text boxes, tracked changes.
    """
    document = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>{doctype}'
        f'<w:document xmlns:w="{W_NS}" xmlns:mc="{MC_NS}" xmlns:wps="{WPS_NS}">'
        f"<w:body>{body}</w:body></w:document>"
    )
    return make_zip(
        {"[Content_Types].xml": b"<Types/>", "word/document.xml": document.encode("utf-8")}
    )


def w_p(text: str) -> str:
    """One WordprocessingML paragraph holding one run of ``text``."""
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def make_pdf_inflate_bomb(inflated_mb: int) -> bytes:
    """A small PDF whose one page content stream inflates to ``inflated_mb`` MB of spaces.

    The stream is compressed block by block, so building the file never holds more than a block
    of the inflated data: only a parser that inflates the whole stream pays the memory.
    """
    compressor = zlib.compressobj(6)
    block = b" " * (1024 * 1024)
    parts = [compressor.compress(block) for _ in range(inflated_mb)]
    parts.append(compressor.flush())
    stream = b"".join(parts)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R >>",
        b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 5\n0000000000 65535 f \n"
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % xref
    return bytes(out)
