"""SQLAlchemy 2 models.

``skills``, ``jobs`` (+ ``job_skills``) and ``resources`` (+ ``resource_skills``) are seeded
from the curated JSON. ``analyses`` and ``analysis_skill_evidence`` hold results. No column
can hold raw resume text: the only free text is ``snippet``, capped at 240 characters by a
CHECK constraint. ``analyses.job_id`` has no foreign key because a pasted job description
(Phase B) is analysed against an ad-hoc role id, ``custom``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Dialect,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    TypeDecorator,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

MAX_SNIPPET_CHARS = 240


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC in Python, naive UTC in the database (same on SQLite and Postgres)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("datetime must be timezone-aware (UTC); got a naive datetime")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class SkillRow(Base):
    __tablename__ = "skills"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    category: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(Text)
    aliases: Mapped[list[str]] = mapped_column(JSON)
    case_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    prerequisites: Mapped[list[str]] = mapped_column(JSON)


class JobRow(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(128))


class JobSkillRow(Base):
    __tablename__ = "job_skills"

    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id"), primary_key=True)
    weight: Mapped[float] = mapped_column(Float)


class ResourceRow(Base):
    __tablename__ = "resources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(256))
    url: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String(16))
    type: Mapped[str] = mapped_column(String(16))
    last_verified_at: Mapped[date] = mapped_column(Date)


class ResourceSkillRow(Base):
    __tablename__ = "resource_skills"

    resource_id: Mapped[str] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id"), primary_key=True)


class UserRow(Base):
    """An account. Only the PBKDF2 hash of the password is stored, never the password itself."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class SessionRow(Base):
    """A sign-in session. ``token_hash`` is the SHA-256 of the token the browser holds, so a
    copy of the database does not hand out live sessions."""

    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)


class AnalysisRow(Base):
    __tablename__ = "analyses"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    job_id: Mapped[str] = mapped_column(String(64), index=True)
    score: Mapped[float] = mapped_column(Float)
    potential_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    matcher_mode: Mapped[str] = mapped_column(String(16))
    parser_version: Mapped[str] = mapped_column(String(16))
    taxonomy_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    # Who owns this result. NULL when accounts are off, or for a result made before accounts
    # existed. With accounts on, an unowned result belongs to nobody and is not readable.
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )

    evidence: Mapped[list[AnalysisSkillEvidenceRow]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(AnalysisSkillEvidenceRow.weight.desc(), AnalysisSkillEvidenceRow.skill_id)",
    )


class AnalysisSkillEvidenceRow(Base):
    __tablename__ = "analysis_skill_evidence"
    __table_args__ = (
        CheckConstraint(
            "status IN ('matched', 'uncertain', 'potentially_missing')", name="ck_evidence_status"
        ),
        CheckConstraint(
            "method IS NULL OR method IN ('keyword', 'semantic')", name="ck_evidence_method"
        ),
        CheckConstraint(
            f"snippet IS NULL OR length(snippet) <= {MAX_SNIPPET_CHARS}",
            name="ck_evidence_snippet_length",
        ),
    )

    analysis_id: Mapped[UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(32))
    weight: Mapped[float] = mapped_column(Float)
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    method: Mapped[str | None] = mapped_column(String(16), nullable=True)
    similarity: Mapped[float | None] = mapped_column(Float, nullable=True)

    analysis: Mapped[AnalysisRow] = relationship(back_populates="evidence")
