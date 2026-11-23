"""The PDF export: a result someone can send to a mentor."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pdfplumber

from app.schemas.analysis import AnalysisOut
from app.services.pdf_export import build_pdf


def sample_analysis() -> AnalysisOut:
    now = datetime.now(UTC)
    return AnalysisOut(
        id=uuid4(),
        job_id="junior-backend-engineer",
        job_title="Junior Backend Engineer",
        score=85.0,
        potential_score=None,
        matcher_mode="keyword",
        parser_version="1",
        taxonomy_version="2026.11.23",
        created_at=now,
        expires_at=now + timedelta(hours=24),
        skills=[
            {
                "skill_id": "python",
                "name": "Python",
                "category": "language",
                "status": "matched",
                "weight": 0.25,
                "evidence": {
                    "snippet": "Skills: Python, SQL, PostgreSQL, Git",
                    "start": 8,
                    "end": 14,
                    "method": "keyword",
                    "similarity": None,
                },
            },
            {
                "skill_id": "linux",
                "name": "Linux",
                "category": "devops",
                "status": "potentially_missing",
                "weight": 0.05,
                "evidence": None,
            },
        ],
        gaps=[{"skill_id": "linux", "name": "Linux", "weight": 0.05}],
        resources=[
            {
                "id": "res-008",
                "title": "The Linux command line for beginners",
                "url": "https://ubuntu.com/tutorials/command-line-for-beginners",
                "level": "beginner",
                "type": "course",
                "covered_skill_ids": ["linux"],
                "gap_weight": 0.05,
            }
        ],
        roadmap=[{"skill_id": "linux", "name": "Linux", "weight": 0.05, "required": True}],
        category_coverage={"language": 100.0, "devops": 44.444444},
    )


def text_of(pdf_bytes: bytes) -> str:
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def test_the_bytes_are_a_pdf() -> None:
    assert build_pdf(sample_analysis()).startswith(b"%PDF-")


def test_the_pdf_names_the_role_and_the_score() -> None:
    text = text_of(build_pdf(sample_analysis()))

    assert "Junior Backend Engineer" in text
    assert "85" in text


def test_the_pdf_shows_the_evidence_behind_a_matched_skill() -> None:
    text = text_of(build_pdf(sample_analysis()))

    assert "Python" in text
    assert "Skills: Python, SQL, PostgreSQL, Git" in text


def test_the_pdf_lists_a_missing_skill() -> None:
    text = text_of(build_pdf(sample_analysis()))

    assert "Linux" in text
    assert "Potentially missing" in text


def test_the_pdf_links_the_resources() -> None:
    text = text_of(build_pdf(sample_analysis()))

    assert "The Linux command line for beginners" in text
    assert "https://ubuntu.com/tutorials/command-line-for-beginners" in text


def test_the_pdf_carries_both_disclaimers() -> None:
    text = text_of(build_pdf(sample_analysis()))

    assert "A missing keyword does not prove a missing skill." in text
    assert "A present keyword does not prove proficiency." in text


def test_the_pdf_calls_the_number_coverage_not_a_probability() -> None:
    text = text_of(build_pdf(sample_analysis()))

    assert "Coverage" in text
    assert "probab" not in text.lower()


def test_the_pdf_includes_the_roadmap() -> None:
    text = text_of(build_pdf(sample_analysis()))

    assert "Roadmap" in text
    assert "Linux" in text


def test_the_pdf_never_carries_raw_resume_text_beyond_the_stored_snippets() -> None:
    text = text_of(build_pdf(sample_analysis()))

    # The only resume text in the PDF is the snippet that backs a result.
    assert "Skills: Python, SQL, PostgreSQL, Git" in text
    assert "jane.doe@example.com" not in text
