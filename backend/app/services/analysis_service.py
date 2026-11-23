"""Orchestrates parse -> normalise -> extract -> classify -> score -> recommend -> store.

The only layer that touches both ``ml`` and ``db``. Raw resume text lives only inside
``analyze`` and is never logged, returned or stored; only the evidence snippets are.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AppError, ModelUnavailable
from app.db.repositories import AnalysisRecord, AnalysisRepository, EvidenceRecord
from app.ml.catalog import RESERVED_JOB_ID, Catalog, Job, JobSkill
from app.ml.categories import category_coverage
from app.ml.classifier import (
    Evidence,
    SkillResult,
    Status,
    classify,
    keyword_score,
    potential_score,
)
from app.ml.extractor import SkillMatcher
from app.ml.normalize import normalize
from app.ml.resources import recommend
from app.ml.roadmap import build_roadmap
from app.ml.tips import resume_tips
from app.ml.whatif import UnknownSkill, what_if
from app.parsing.resume import (
    MAX_TEXT_CHARS,
    PARSER_VERSION,
    ParsedResume,
    ParseError,
    parse_resume,
)
from app.schemas.analysis import (
    AnalysisCreatedOut,
    AnalysisOut,
    AnalysisSummaryOut,
    EvidenceOut,
    GapOut,
    ResourceOut,
    SkillResultOut,
)
from app.schemas.extras import RoadmapStepOut, RoleRankOut, TipOut, WhatIfOut
from app.services.auth_service import AuthService

CUSTOM_JOB_TITLE = "Pasted job description"
MAX_JOB_TEXT_CHARS = 20_000


class SemanticMatcher(Protocol):
    """What the service needs from the semantic tier (kept free of numpy imports)."""

    @property
    def status(self) -> str: ...

    def warm(self) -> None: ...

    def find(self, text: str, missing_skill_ids: Sequence[str]) -> Mapping[str, Evidence]: ...


class UnavailableTier:
    """Stands in for the tier when the semantic dependencies are missing: every use is a 503."""

    status = "failed"

    def warm(self) -> None:
        raise ModelUnavailable("the semantic dependencies are not installed")

    def find(self, text: str, missing_skill_ids: Sequence[str]) -> Mapping[str, Evidence]:
        raise ModelUnavailable("the semantic dependencies are not installed")


def utcnow() -> datetime:
    return datetime.now(UTC)


def _analysable_text(raw: str) -> str:
    """The normalised resume text, cut at ``MAX_TEXT_CHARS``.

    The parser already caps what it returns, but normalising can grow text (one ligature folds to
    eighteen characters), so the cap is applied again to what the matcher actually reads.
    """
    return normalize(raw)[:MAX_TEXT_CHARS]


def _utf16_index(text: str, index: int) -> int:
    """``index`` (a code-point offset into ``text``) as a UTF-16 code-unit offset.

    The browser slices strings by UTF-16 units, so the API speaks that unit: an emoji before the
    match would otherwise shift every highlight by one.
    """
    return len(text[:index].encode("utf-16-le", errors="surrogatepass")) // 2


def _evidence_record(result: SkillResult) -> EvidenceRecord:
    evidence = result.evidence
    return EvidenceRecord(
        skill_id=result.skill_id,
        status=result.status.value,
        weight=result.weight,
        snippet=evidence.snippet if evidence else None,
        start=evidence.start if evidence else None,
        end=evidence.end if evidence else None,
        method=evidence.method if evidence else None,
        similarity=evidence.similarity if evidence else None,
    )


def _results_from_record(record: AnalysisRecord) -> list[SkillResult]:
    """Rebuild the classifier's results from the stored evidence rows.

    The roadmap and the category chart are derived from these, so they are the same on the
    response that created the analysis and on a later reload of it.
    """
    results: list[SkillResult] = []
    for row in record.evidence:
        evidence = None
        if row.snippet is not None:
            evidence = Evidence(
                snippet=row.snippet,
                start=row.start if row.start is not None else 0,
                end=row.end if row.end is not None else len(row.snippet),
                method="semantic" if row.method == "semantic" else "keyword",
                similarity=row.similarity,
            )
        results.append(
            SkillResult(
                skill_id=row.skill_id,
                status=Status(row.status),
                weight=row.weight,
                evidence=evidence,
            )
        )
    return results


def to_analysis_out(record: AnalysisRecord, catalog: Catalog) -> AnalysisOut:
    """Build the response from a stored record, so POST and a later GET agree exactly."""
    skills: list[SkillResultOut] = []
    for row in record.evidence:  # already ordered by weight desc, skill id
        skill = catalog.skills.get(row.skill_id)
        evidence = None
        if row.snippet is not None:
            start = row.start if row.start is not None else 0
            end = row.end if row.end is not None else len(row.snippet)
            evidence = EvidenceOut(
                snippet=row.snippet,
                start=_utf16_index(row.snippet, start),
                end=_utf16_index(row.snippet, end),
                method="semantic" if row.method == "semantic" else "keyword",
                similarity=row.similarity,
            )
        skills.append(
            SkillResultOut(
                skill_id=row.skill_id,
                name=skill.name if skill else row.skill_id,
                category=skill.category if skill else "unknown",
                status=row.status,  # validated by the DB CHECK
                weight=row.weight,
                evidence=evidence,
            )
        )
    gaps = [
        GapOut(skill_id=s.skill_id, name=s.name, weight=s.weight)
        for s in skills
        if s.status == "potentially_missing"
    ]
    recommendations = recommend({g.skill_id: g.weight for g in gaps}, catalog.resources)
    by_id = {resource.id: resource for resource in catalog.resources}
    resources = [
        ResourceOut(
            id=rec.resource_id,
            title=by_id[rec.resource_id].title,
            url=by_id[rec.resource_id].url,
            level=by_id[rec.resource_id].level,
            type=by_id[rec.resource_id].type,
            covered_skill_ids=list(rec.covered_skill_ids),
            gap_weight=rec.gap_weight,
        )
        for rec in recommendations
    ]
    results = _results_from_record(record)
    job = catalog.jobs.get(record.job_id)
    return AnalysisOut(
        id=record.id,
        job_id=record.job_id,
        job_title=job.title if job else CUSTOM_JOB_TITLE,
        score=record.score,
        potential_score=record.potential_score,
        matcher_mode=record.matcher_mode,
        parser_version=record.parser_version,
        taxonomy_version=record.taxonomy_version,
        created_at=record.created_at,
        expires_at=record.expires_at,
        skills=skills,
        gaps=gaps,
        resources=resources,
        roadmap=[
            RoadmapStepOut(
                skill_id=step.skill_id,
                name=step.name,
                weight=step.weight,
                required=step.required,
            )
            for step in build_roadmap(results, catalog)
        ],
        category_coverage=category_coverage(results, catalog),
    )


class AnalysisService:
    def __init__(
        self,
        catalog: Catalog,
        matcher: SkillMatcher,
        session_factory: sessionmaker[Session],
        settings: Settings,
        now: Callable[[], datetime] = utcnow,
        semantic: SemanticMatcher | None = None,
        auth: AuthService | None = None,
        parser: Callable[[bytes], ParsedResume] = parse_resume,
    ) -> None:
        # ``parser`` is what reads an uploaded file. create_app passes the sandboxed one; the
        # default parses in-process, which is only for tests and scripts with trusted files.
        self._parse = parser
        self._catalog = catalog
        self._matcher = matcher
        self._session_factory = session_factory
        self._settings = settings
        self._now = now
        self._semantic = semantic
        # None means accounts are off: a result is then readable by anyone who has its id,
        # exactly as it was before accounts existed.
        self._auth = auth

    def _job_from_text(self, job_text: str) -> Job:
        """A pasted posting becomes a role: the taxonomy skills it mentions (and does not negate),
        each weighted equally. The text itself is used here and then dropped."""
        if not job_text.strip() or len(job_text) > MAX_JOB_TEXT_CHARS:
            raise AppError("invalid_request")
        hits = sorted(self._matcher.extract(normalize(job_text)).values(), key=lambda h: h.start)
        if not hits:
            raise AppError(
                "unknown_job",
                "We could not find any known skills in that job description.",
                status_code=422,
            )
        weight = 1.0 / len(hits)
        return Job(
            id=RESERVED_JOB_ID,
            title=CUSTOM_JOB_TITLE,
            required=tuple(JobSkill(skill_id=h.skill_id, weight=weight) for h in hits),
        )

    def analyze(
        self,
        data: bytes,
        job_id: str | None = None,
        job_text: str | None = None,
        owner: UUID | None = None,
    ) -> AnalysisCreatedOut:
        if (job_id is None) == (job_text is None):
            raise AppError("invalid_request")  # exactly one of job_id / job_text
        if job_id is not None:
            job = self._catalog.jobs.get(job_id)
            if job is None:
                raise AppError("unknown_job")
        else:
            job = self._job_from_text(job_text or "")
        try:
            parsed = self._parse(data)
        except ParseError as exc:
            raise AppError(exc.code) from None  # drop the cause: library messages may quote bytes

        text = _analysable_text(parsed.text)
        hits = self._matcher.extract(text)
        results = classify(job, hits)
        if self._semantic is not None:
            missing = [r.skill_id for r in results if r.status is Status.POTENTIALLY_MISSING]
            try:
                uncertain = self._semantic.find(text, missing)
            except ModelUnavailable:
                raise AppError("model_unavailable") from None  # never a silent keyword-only answer
            results = classify(job, hits, uncertain)
        results.sort(key=lambda r: (-r.weight, r.skill_id))
        created_at = self._now()
        record = AnalysisRecord(
            id=uuid4(),
            job_id=job.id,
            score=keyword_score(results),
            potential_score=potential_score(results) if self._semantic is not None else None,
            matcher_mode="hybrid" if self._semantic is not None else "keyword",
            parser_version=PARSER_VERSION,
            taxonomy_version=self._catalog.taxonomy_version,
            created_at=created_at,
            expires_at=created_at + timedelta(hours=self._settings.resume_ttl_hours),
            evidence=tuple(_evidence_record(r) for r in results),
            user_id=owner,
        )
        with self._session_factory() as db:
            repository = AnalysisRepository(db)
            repository.delete_expired(created_at)  # opportunistic TTL cleanup
            repository.add(record)
            db.commit()
        result = to_analysis_out(record, self._catalog)
        # The tips need the resume text, which is dropped here and never stored: they are
        # returned with this response and are gone on the next reload.
        return AnalysisCreatedOut(
            **result.model_dump(),
            tips=[TipOut(code=tip.code, message=tip.message) for tip in resume_tips(text)],
        )

    def _require_record(self, db: Session, analysis_id: UUID, owner: UUID | None) -> AnalysisRecord:
        """The stored analysis, or the error that should be shown for it.

        With accounts on, a result belongs to the person who made it. Somebody else's result is
        reported as ``not_found``, never as ``forbidden``: otherwise the ids could be probed.
        """
        repository = AnalysisRepository(db)
        record = repository.get(analysis_id)
        if record is None:
            raise AppError("not_found")
        if self._auth is not None and (owner is None or record.user_id != owner):
            raise AppError("not_found")
        if record.expires_at <= self._now():
            # Say "expired" once, and make it true: the snippets are deleted, not just hidden.
            repository.delete(analysis_id)
            db.commit()
            raise AppError("expired")
        return record

    def get(self, analysis_id: UUID, owner: UUID | None = None) -> AnalysisOut:
        with self._session_factory() as db:
            record = self._require_record(db, analysis_id, owner)
        return to_analysis_out(record, self._catalog)

    def history(self, owner: UUID) -> list[AnalysisSummaryOut]:
        """The caller's own results, newest first."""
        with self._session_factory() as db:
            summaries = AnalysisRepository(db).list_summaries_for_user(owner)
        rows: list[AnalysisSummaryOut] = []
        for summary in summaries:
            job = self._catalog.jobs.get(summary.job_id)
            rows.append(
                AnalysisSummaryOut(
                    id=summary.id,
                    job_id=summary.job_id,
                    job_title=job.title if job else CUSTOM_JOB_TITLE,
                    score=summary.score,
                    potential_score=summary.potential_score,
                    matcher_mode=summary.matcher_mode,
                    created_at=summary.created_at,
                    expires_at=summary.expires_at,
                )
            )
        return rows

    def what_if(self, analysis_id: UUID, add: str, owner: UUID | None = None) -> WhatIfOut:
        """The score this analysis would have if one more skill were matched."""
        with self._session_factory() as db:
            record = self._require_record(db, analysis_id, owner)
        try:
            outcome = what_if(_results_from_record(record), add, self._catalog)
        except UnknownSkill:
            raise AppError("not_found") from None
        return WhatIfOut(
            added_skill_id=outcome.added_skill_id,
            before=outcome.before,
            after=outcome.after,
            delta=outcome.delta,
        )

    def rank_roles(self, data: bytes) -> list[RoleRankOut]:
        """Score every curated role against one resume.

        A preview, not a result: nothing is stored and no analysis id comes back.
        """
        try:
            parsed = self._parse(data)
        except ParseError as exc:
            raise AppError(exc.code) from None  # drop the cause: library messages may quote bytes
        hits = self._matcher.extract(_analysable_text(parsed.text))
        rows = [
            RoleRankOut(
                job_id=job.id,
                title=job.title,
                score=keyword_score(classify(job, hits)),
            )
            for job in self._catalog.jobs.values()
        ]
        rows.sort(key=lambda row: (-row.score, row.title))
        return rows

    def delete(self, analysis_id: UUID, owner: UUID | None = None) -> None:
        """Remove a result and its evidence. An expired result can still be deleted: the user
        asked for it to go, and it is gone either way."""
        with self._session_factory() as db:
            repository = AnalysisRepository(db)
            record = repository.get(analysis_id)
            if record is None:
                raise AppError("not_found")
            if self._auth is not None and (owner is None or record.user_id != owner):
                raise AppError("not_found")
            repository.delete(analysis_id)
            db.commit()

    def list_skills(self) -> list[tuple[str, str, str]]:
        return [(s.id, s.name, s.category) for s in self._catalog.skills.values()]
