"""Write the synthetic sample resumes to ``samples/`` (run from ``backend/``).

    uv run python -m scripts.make_samples

Every person, address and employer here is invented. The files exist so the application can be
shown without a real resume: each one is built to demonstrate something specific (a strong match,
paraphrased skills for the semantic tier, a Word file, keywords in a hobby line, negation).
``tests/api/test_samples.py`` pins what each one produces.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.shared import Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


@dataclass(frozen=True)
class Section:
    title: str
    paragraphs: tuple[str, ...] = ()
    bullets: tuple[str, ...] = ()


@dataclass(frozen=True)
class Resume:
    filename: str
    name: str
    headline: str
    sections: tuple[Section, ...]


RESUMES: tuple[Resume, ...] = (
    Resume(
        "01-backend-strong.pdf",
        "Priya Nair",
        "Final-year B.Tech, Computer Science | priya.nair.sample@example.com | Synthetic sample",
        (
            Section(
                "Summary",
                ("Backend developer who ships small services with tests and automation.",),
            ),
            Section(
                "Skills",
                (
                    "Python, SQL, PostgreSQL, REST APIs, Git, Docker, Linux, unit testing "
                    "with pytest, CI/CD with GitHub Actions, Agile (Scrum)",
                ),
            ),
            Section(
                "Projects",
                bullets=(
                    "Library Manager API: built REST APIs in Python with a PostgreSQL database "
                    "and wrote SQL migrations.",
                    "Packaged the service with Docker and deployed it to a Linux server.",
                    "Wrote unit tests with pytest and ran them in a CI/CD pipeline on GitHub "
                    "Actions for every pull request.",
                    "Worked in two-week Agile sprints with a team of four, using Git branches.",
                ),
            ),
            Section(
                "Education",
                ("B.Tech in Computer Science, expected 2027.",),
            ),
        ),
    ),
    Resume(
        "02-backend-student-paraphrased.pdf",
        "Aarav Sharma",
        "Final-year B.Tech, Computer Science | aarav.sample@example.com | Synthetic sample",
        (
            Section(
                "Summary",
                (
                    "Backend-minded student who enjoys building small services and learning in "
                    "public. Looking for a junior backend role.",
                ),
            ),
            Section("Skills", ("Python, SQL, PostgreSQL, Git",)),
            Section(
                "Projects",
                bullets=(
                    "Library Manager API: built REST APIs for books, members and loans, backed "
                    "by a PostgreSQL database.",
                    "Packaged the service into containers for deployment.",
                    "Set up an automated pipeline that builds and checks the code on every commit.",
                    "Campus Events App (team of four): wrote SQL queries to list and filter "
                    "events; used Git branches and pull requests to review each other's work.",
                    "I have not worked with Kubernetes yet.",
                ),
            ),
            Section(
                "Education",
                (
                    "B.Tech in Computer Science, expected 2027. Courses: Databases, Data "
                    "Structures, Operating Systems.",
                ),
            ),
        ),
    ),
    Resume(
        "03-data-analyst.pdf",
        "Rohan Verma",
        "B.Sc. Statistics graduate | rohan.verma.sample@example.com | Synthetic sample",
        (
            Section(
                "Summary",
                ("Analyst who turns messy tables into clear charts and decisions.",),
            ),
            Section(
                "Skills",
                (
                    "SQL, Python, pandas, NumPy, Microsoft Excel, data visualization with "
                    "Matplotlib, scikit-learn, Git, statistics",
                ),
            ),
            Section(
                "Projects",
                bullets=(
                    "Retail sales dashboard: wrote SQL queries to combine 5 tables, cleaned "
                    "the data with pandas and NumPy, and built charts for the weekly review.",
                    "Churn model: trained a scikit-learn classifier and explained the result "
                    "with data visualization for non-technical readers.",
                    "Built Excel workbooks with pivot tables for the finance team.",
                    "Kept all analysis notebooks in Git with clear commit messages.",
                ),
            ),
            Section(
                "Education",
                ("B.Sc. in Statistics, 2026. Courses: regression analysis, probability.",),
            ),
        ),
    ),
    Resume(
        "04-frontend-developer.docx",
        "Sneha Iyer",
        "B.Tech Information Technology | sneha.iyer.sample@example.com | Synthetic sample",
        (
            Section(
                "Summary",
                ("Frontend developer who cares about fast, accessible interfaces.",),
            ),
            Section(
                "Skills",
                (
                    "JavaScript, TypeScript, React, HTML, CSS, responsive design, Git, "
                    "unit tests with Jest, web accessibility (WCAG)",
                ),
            ),
            Section(
                "Projects",
                bullets=(
                    "Portfolio site: built with React and TypeScript, fully responsive design "
                    "from phone to desktop.",
                    "Wrote unit tests with Jest for the form and navigation components.",
                    "Checked every page against WCAG and fixed colour contrast and keyboard "
                    "focus problems.",
                    "Styled components with modern CSS and semantic HTML; managed work with Git.",
                ),
            ),
            Section("Education", ("B.Tech in Information Technology, expected 2027.",)),
        ),
    ),
    Resume(
        "05-ml-engineer.pdf",
        "Karan Malhotra",
        "B.Tech, Artificial Intelligence | karan.malhotra.sample@example.com | Synthetic sample",
        (
            Section(
                "Summary",
                ("Machine learning student who trains, evaluates and ships small models.",),
            ),
            Section(
                "Skills",
                (
                    "Python, machine learning, deep learning, PyTorch, scikit-learn, pandas, "
                    "NumPy, statistics, SQL, Git, Docker",
                ),
            ),
            Section(
                "Projects",
                bullets=(
                    "Image classifier: trained a deep learning model in PyTorch and tracked "
                    "accuracy against a scikit-learn baseline.",
                    "Prepared training data with pandas and NumPy and queried features from a "
                    "SQL database.",
                    "Used statistics (confidence intervals, significance tests) to compare "
                    "model versions.",
                    "Packaged the model behind a small API in a Docker container; code in Git.",
                ),
            ),
            Section("Education", ("B.Tech in Artificial Intelligence, expected 2027.",)),
        ),
    ),
    Resume(
        "06-needs-work.pdf",
        "Meera Kapoor",
        "Second-year student | meera.kapoor.sample@example.com | Synthetic sample",
        (
            Section(
                "About me",
                ("I like computers and I am looking for an internship.",),
            ),
            Section(
                "Skills",
                (
                    "Microsoft Word, teamwork, communication. I have no experience with Docker "
                    "and have never used Kubernetes. Not familiar with SQL yet.",
                ),
            ),
            Section(
                "Interests",
                (
                    "Gaming, cricket, watching videos about Python and Linux, and learning "
                    "about Git.",
                ),
            ),
        ),
    ),
)


def write_pdf(resume: Resume, path: Path) -> None:
    ink = colors.HexColor("#1f3a5f")
    name = ParagraphStyle("n", fontName="Helvetica-Bold", fontSize=20, leading=24, spaceAfter=2)
    sub = ParagraphStyle(
        "s", fontName="Helvetica", fontSize=9.5, leading=13, textColor=colors.HexColor("#555555")
    )
    head = ParagraphStyle(
        "h",
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        spaceBefore=10,
        spaceAfter=3,
        textColor=ink,
    )
    body = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=14)
    story: list[object] = [
        Paragraph(resume.name, name),
        Paragraph(resume.headline, sub),
        HRFlowable(width="100%", color=colors.HexColor("#cccccc"), spaceBefore=6, spaceAfter=2),
    ]
    for section in resume.sections:
        story.append(Paragraph(section.title, head))
        story.extend(Paragraph(text, body) for text in section.paragraphs)
        if section.bullets:
            story.append(
                ListFlowable(
                    [ListItem(Paragraph(text, body), leftIndent=10) for text in section.bullets],
                    bulletType="bullet",
                    start="-",  # a plain dash: every PDF reader extracts it as text
                    leftIndent=12,
                )
            )
        story.append(Spacer(1, 2))
    SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"{resume.name} (synthetic sample resume)",
        author="SkillBridge AI samples",
    ).build(story)


def write_docx(resume: Resume, path: Path) -> None:
    document = Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    document.add_heading(resume.name, level=0)
    document.add_paragraph(resume.headline)
    for section in resume.sections:
        document.add_heading(section.title, level=1)
        for text in section.paragraphs:
            document.add_paragraph(text)
        for text in section.bullets:
            document.add_paragraph(text, style="List Bullet")
    document.save(str(path))


def main() -> None:
    SAMPLES_DIR.mkdir(exist_ok=True)
    for resume in RESUMES:
        target = SAMPLES_DIR / resume.filename
        (write_docx if resume.filename.endswith(".docx") else write_pdf)(resume, target)
        print("wrote", target.relative_to(SAMPLES_DIR.parent))


if __name__ == "__main__":
    main()
