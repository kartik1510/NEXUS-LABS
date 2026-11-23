"""Repositories and seeding. Services talk to plain dataclasses, never to ORM rows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import (
    AnalysisRow,
    AnalysisSkillEvidenceRow,
    JobRow,
    JobSkillRow,
    ResourceRow,
    ResourceSkillRow,
    SkillRow,
)
from app.ml.catalog import Catalog


@dataclass(frozen=True)
class EvidenceRecord:
    skill_id: str
    status: str
    weight: float
    snippet: str | None
    start: int | None
    end: int | None
    method: str | None
    similarity: float | None


@dataclass(frozen=True)
class AnalysisRecord:
    """A stored analysis. ``evidence`` is ordered by weight descending, then skill id."""

    id: UUID
    job_id: str
    score: float
    potential_score: float | None
    matcher_mode: str
    parser_version: str
    taxonomy_version: str
    created_at: datetime
    expires_at: datetime
    evidence: tuple[EvidenceRecord, ...]
    user_id: UUID | None = None


@dataclass(frozen=True)
class AnalysisSummary:
    """One row of the caller's history. No evidence: a list does not need the snippets."""

    id: UUID
    job_id: str
    score: float
    potential_score: float | None
    matcher_mode: str
    created_at: datetime
    expires_at: datetime


class AnalysisRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, record: AnalysisRecord) -> None:
        for name, moment in (("created_at", record.created_at), ("expires_at", record.expires_at)):
            if moment.tzinfo is None:
                raise ValueError(f"{name} must be a timezone-aware (UTC) datetime")
        row = AnalysisRow(
            id=record.id,
            job_id=record.job_id,
            score=record.score,
            potential_score=record.potential_score,
            matcher_mode=record.matcher_mode,
            parser_version=record.parser_version,
            taxonomy_version=record.taxonomy_version,
            created_at=record.created_at,
            expires_at=record.expires_at,
            user_id=record.user_id,
            evidence=[
                AnalysisSkillEvidenceRow(
                    skill_id=e.skill_id,
                    status=e.status,
                    weight=e.weight,
                    snippet=e.snippet,
                    start=e.start,
                    end=e.end,
                    method=e.method,
                    similarity=e.similarity,
                )
                for e in record.evidence
            ],
        )
        self._session.add(row)
        self._session.flush()

    def get(self, analysis_id: UUID) -> AnalysisRecord | None:
        row = self._session.get(AnalysisRow, analysis_id)
        if row is None:
            return None
        return AnalysisRecord(
            id=row.id,
            job_id=row.job_id,
            score=row.score,
            potential_score=row.potential_score,
            matcher_mode=row.matcher_mode,
            parser_version=row.parser_version,
            taxonomy_version=row.taxonomy_version,
            created_at=row.created_at,
            expires_at=row.expires_at,
            user_id=row.user_id,
            evidence=tuple(
                EvidenceRecord(
                    skill_id=e.skill_id,
                    status=e.status,
                    weight=e.weight,
                    snippet=e.snippet,
                    start=e.start,
                    end=e.end,
                    method=e.method,
                    similarity=e.similarity,
                )
                for e in row.evidence
            ),
        )

    def list_summaries_for_user(self, user_id: UUID) -> list[AnalysisSummary]:
        """The user's analyses, newest first."""
        rows = self._session.execute(
            select(AnalysisRow)
            .where(AnalysisRow.user_id == user_id)
            .order_by(AnalysisRow.created_at.desc(), AnalysisRow.id)
        ).scalars()
        return [
            AnalysisSummary(
                id=row.id,
                job_id=row.job_id,
                score=row.score,
                potential_score=row.potential_score,
                matcher_mode=row.matcher_mode,
                created_at=row.created_at,
                expires_at=row.expires_at,
            )
            for row in rows
        ]

    def delete(self, analysis_id: UUID) -> bool:
        row = self._session.get(AnalysisRow, analysis_id)
        if row is None:
            return False
        self._session.delete(row)
        self._session.flush()
        return True

    def delete_expired(self, now: datetime) -> int:
        """Delete analyses with ``expires_at <= now`` (evidence goes with them via ON DELETE
        CASCADE). Returns how many analyses were deleted."""
        result = self._session.execute(delete(AnalysisRow).where(AnalysisRow.expires_at <= now))
        self._session.expire_all()
        return int(result.rowcount or 0)  # type: ignore[attr-defined]


def seed_catalog(session: Session, catalog: Catalog) -> None:
    """Idempotently load skills, jobs and resources from the curated catalog."""
    for skill in catalog.skills.values():
        session.merge(
            SkillRow(
                id=skill.id,
                name=skill.name,
                category=skill.category,
                description=skill.description,
                aliases=list(skill.aliases),
                case_sensitive=skill.case_sensitive,
                prerequisites=list(skill.prerequisites),
            )
        )
    for job in catalog.jobs.values():
        session.merge(JobRow(id=job.id, title=job.title))
        session.flush()
        session.execute(delete(JobSkillRow).where(JobSkillRow.job_id == job.id))
        session.add_all(
            JobSkillRow(job_id=job.id, skill_id=r.skill_id, weight=r.weight) for r in job.required
        )
    for resource in catalog.resources:
        session.merge(
            ResourceRow(
                id=resource.id,
                title=resource.title,
                url=resource.url,
                level=resource.level,
                type=resource.type,
                last_verified_at=resource.last_verified_at,
            )
        )
        session.flush()
        session.execute(delete(ResourceSkillRow).where(ResourceSkillRow.resource_id == resource.id))
        session.add_all(
            ResourceSkillRow(resource_id=resource.id, skill_id=skill_id)
            for skill_id in dict.fromkeys(resource.skills)
        )
    session.flush()
