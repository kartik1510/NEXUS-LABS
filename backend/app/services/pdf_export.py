"""Builds the PDF a candidate sends to a mentor.

A pure function over the response model: the PDF shows exactly what the API returns, so it can
never contain more than the result does. No resume text beyond the snippets that back a skill,
no file name, no user id.

The renderer is deliberately plain: reportlab's platypus flowables, no template file, no images.
"""

from __future__ import annotations

import io
from collections.abc import Iterable

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

from app.schemas.analysis import AnalysisOut, SkillResultOut

INK = colors.HexColor("#0b3b5b")
INK_SOFT = colors.HexColor("#4a5b66")
RULE = colors.HexColor("#d6dde1")
ACCENT = colors.HexColor("#1f7a5c")

STATUS_TITLES = {
    "matched": "Matched",
    "uncertain": "Uncertain",
    "potentially_missing": "Potentially missing",
}
STATUS_ORDER = ("matched", "uncertain", "potentially_missing")


def build_pdf(analysis: AnalysisOut) -> bytes:
    """The PDF for one analysis."""
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"SkillBridge AI — {analysis.job_title}",
        author="SkillBridge AI",
        subject="Resume skill-gap analysis",
    )
    document.build(_flowables(analysis))
    return buffer.getvalue()


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "sbTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=INK,
            alignment=TA_LEFT,
            spaceAfter=2,
        ),
        "subtitle": ParagraphStyle(
            "sbSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=INK_SOFT,
            spaceAfter=10,
        ),
        "heading": ParagraphStyle(
            "sbHeading",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=16,
            textColor=INK,
            spaceBefore=12,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "sbBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=colors.black,
            spaceAfter=4,
        ),
        "skill": ParagraphStyle(
            "sbSkill",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            textColor=INK,
            spaceAfter=1,
        ),
        "quote": ParagraphStyle(
            "sbQuote",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=9,
            leading=12,
            textColor=INK_SOFT,
            leftIndent=8,
            spaceAfter=2,
        ),
        "note": ParagraphStyle(
            "sbNote",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11,
            textColor=INK_SOFT,
            spaceAfter=2,
        ),
    }


def _flowables(analysis: AnalysisOut) -> list[object]:
    styles = _styles()
    story: list[object] = []

    story.append(Paragraph("SkillBridge AI", styles["title"]))
    story.append(Paragraph(analysis.job_title, styles["subtitle"]))
    story.append(HRFlowable(width="100%", color=RULE, spaceAfter=10))

    matched = sum(1 for skill in analysis.skills if skill.status == "matched")
    story.append(
        Paragraph(
            f"<b>Coverage: {analysis.score:.0f}%</b> — {matched} of {len(analysis.skills)} "
            f"skills this role asks for have a keyword in the resume.",
            styles["body"],
        )
    )
    story.append(
        Paragraph(
            "Coverage is the weighted share of the role's skills that have a keyword in the "
            "resume. It says nothing about how well you would do the job.",
            styles["note"],
        )
    )
    story.append(Spacer(1, 6))
    story.append(Paragraph("A missing keyword does not prove a missing skill.", styles["body"]))
    story.append(Paragraph("A present keyword does not prove proficiency.", styles["body"]))
    story.append(Spacer(1, 8))

    for status in STATUS_ORDER:
        skills = [skill for skill in analysis.skills if skill.status == status]
        if not skills:
            continue
        story.append(Paragraph(f"{STATUS_TITLES[status]} ({len(skills)})", styles["heading"]))
        story.append(_skill_items(skills, styles))
        story.append(Spacer(1, 6))

    if analysis.roadmap:
        story.append(Paragraph("Roadmap", styles["heading"]))
        story.append(
            Paragraph(
                "The order to learn the gaps in. A skill the role does not ask for is listed "
                "only when something else needs it first.",
                styles["note"],
            )
        )
        story.append(
            ListFlowable(
                [
                    ListItem(
                        Paragraph(
                            f"{step.name} — {step.weight * 100:.0f}% of this role"
                            if step.required
                            else f"{step.name} — a prerequisite to learn first",
                            styles["body"],
                        )
                    )
                    for step in analysis.roadmap
                ],
                bulletType="1",
                leftIndent=14,
            )
        )
        story.append(Spacer(1, 6))

    if analysis.resources:
        story.append(Paragraph("Where to learn them", styles["heading"]))
        story.append(
            ListFlowable(
                [
                    ListItem(
                        Paragraph(
                            f"{resource.title} ({resource.level}, {resource.type})<br/>"
                            f"<font color='#4a5b66'>{resource.url}</font>",
                            styles["body"],
                        )
                    )
                    for resource in analysis.resources
                ],
                bulletType="bullet",
                leftIndent=14,
            )
        )

    if any(
        skill.evidence is not None and not _drawable(skill.evidence.snippet)
        for skill in analysis.skills
    ):
        story.append(Spacer(1, 6))
        story.append(
            Paragraph(
                "Some characters in the resume sentences above are in a script this PDF cannot "
                "draw, so they appear as &ldquo;?&rdquo;. They could not be shown here; the "
                "result in the app shows them as written.",
                styles["note"],
            )
        )

    story.append(Spacer(1, 12))
    story.append(HRFlowable(width="100%", color=RULE, spaceAfter=6))
    story.append(
        Paragraph(
            "Generated by SkillBridge AI, a student prototype. It reads keywords, so treat this "
            "as a starting point for a conversation, not a verdict. "
            f"This copy was made on {analysis.created_at.date().isoformat()}.",
            styles["note"],
        )
    )
    return story


def _skill_items(skills: Iterable[SkillResultOut], styles: dict[str, ParagraphStyle]) -> object:
    items: list[ListItem] = []
    for skill in skills:
        parts = [
            Paragraph(f"{skill.name} — {skill.weight * 100:.0f}% of this role", styles["skill"])
        ]
        evidence = skill.evidence
        if evidence is None:
            parts.append(Paragraph("No keyword found for this skill.", styles["quote"]))
        else:
            parts.append(Paragraph(f"&ldquo;{_escape(evidence.snippet)}&rdquo;", styles["quote"]))
            if evidence.method == "semantic" and evidence.similarity is not None:
                parts.append(
                    Paragraph(
                        f"Similarity {evidence.similarity:.2f} (semantic match, not a keyword).",
                        styles["note"],
                    )
                )
        items.append(ListItem(parts, leftIndent=10))
    return ListFlowable(items, bulletType="bullet", leftIndent=12)


def _drawable(text: str) -> bool:
    """Whether the built-in PDF fonts (Windows Latin-1) can draw every character of ``text``."""
    try:
        text.encode("cp1252")
    except UnicodeEncodeError:
        return False
    return True


def _escape(text: str) -> str:
    """Resume snippets are user text: they must not be read as markup, and characters the font
    cannot draw become ``?`` (the font would otherwise print unrelated filler glyphs for them)."""
    drawable = "".join(char if _drawable(char) else "?" for char in text)
    return (
        drawable.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ")
    )
