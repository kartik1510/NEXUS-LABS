"""Curated data catalog: skills, roles (jobs) and learning resources.

The three JSON files in ``data/`` drive every result, so the loader is strict: any
problem raises :class:`CatalogError` naming the file and entry. This module reads files
but has no web or database imports.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

CATEGORIES = frozenset({"language", "framework", "data", "devops", "web", "practices"})
LEVELS = frozenset({"beginner", "intermediate", "advanced"})
RESOURCE_TYPES = frozenset({"course", "docs", "video", "book"})
WEIGHT_SUM_TOLERANCE = 1e-6
RESERVED_JOB_ID = "custom"  # the ad-hoc role built from a pasted job description

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class CatalogError(ValueError):
    """The curated data is malformed or inconsistent."""


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    category: str
    aliases: tuple[str, ...]
    description: str
    case_sensitive: bool = False
    prerequisites: tuple[str, ...] = ()


@dataclass(frozen=True)
class JobSkill:
    skill_id: str
    weight: float


@dataclass(frozen=True)
class Job:
    id: str
    title: str
    required: tuple[JobSkill, ...]


@dataclass(frozen=True)
class Resource:
    id: str
    title: str
    url: str
    skills: tuple[str, ...]
    level: str
    type: str
    last_verified_at: date


@dataclass(frozen=True)
class Catalog:
    skills: dict[str, Skill]
    jobs: dict[str, Job]
    resources: tuple[Resource, ...]
    taxonomy_version: str


def _read_json(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CatalogError(f"{path.name}: file not found in {path.parent}") from exc
    except (OSError, ValueError) as exc:
        raise CatalogError(f"{path.name}: cannot read as JSON ({exc})") from exc
    if not isinstance(doc, dict):
        raise CatalogError(f"{path.name}: top level must be an object")
    return doc


def _entries(doc: dict[str, Any], key: str, filename: str) -> list[dict[str, Any]]:
    entries = doc.get(key)
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise CatalogError(f"{filename}: '{key}' must be a list of objects")
    return entries


def _field(entry: dict[str, Any], name: str, kind: type, where: str) -> Any:
    if name not in entry:
        raise CatalogError(f"{where}: missing required field '{name}'")
    value = entry[name]
    if not isinstance(value, kind) or isinstance(value, bool) and kind is not bool:
        raise CatalogError(f"{where}: field '{name}' must be {kind.__name__}")
    return value


def _check_id(value: str, where: str) -> None:
    if not _ID_RE.match(value):
        raise CatalogError(f"{where}: id '{value}' must match {_ID_RE.pattern}")


def _str_list(entry: dict[str, Any], name: str, where: str, *, required: bool) -> tuple[str, ...]:
    if name not in entry:
        if required:
            raise CatalogError(f"{where}: missing required field '{name}'")
        return ()
    values = entry[name]
    if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
        raise CatalogError(f"{where}: field '{name}' must be a list of non-empty strings")
    return tuple(values)


def _load_skills(data_dir: Path) -> tuple[dict[str, Skill], str]:
    doc = _read_json(data_dir / "skills.json")
    version = _field(doc, "version", str, "skills.json")
    skills: dict[str, Skill] = {}
    for entry in _entries(doc, "skills", "skills.json"):
        skill_id = _field(entry, "id", str, "skills.json entry")
        where = f"skills.json skill '{skill_id}'"
        _check_id(skill_id, where)
        if skill_id in skills:
            raise CatalogError(f"{where}: duplicate id")
        category = _field(entry, "category", str, where)
        if category not in CATEGORIES:
            raise CatalogError(f"{where}: unknown category '{category}'")
        case_sensitive = entry.get("case_sensitive", False)
        if not isinstance(case_sensitive, bool):
            raise CatalogError(f"{where}: field 'case_sensitive' must be bool")
        skills[skill_id] = Skill(
            id=skill_id,
            name=_field(entry, "name", str, where).strip() or _fail(where, "name is empty"),
            category=category,
            aliases=_str_list(entry, "aliases", where, required=True),
            description=_field(entry, "description", str, where),
            case_sensitive=case_sensitive,
            prerequisites=_str_list(entry, "prerequisites", where, required=False),
        )
    for skill in skills.values():
        for prerequisite in skill.prerequisites:
            if prerequisite not in skills:
                raise CatalogError(
                    f"skills.json skill '{skill.id}': unknown prerequisite '{prerequisite}'"
                )
    return skills, version


def _fail(where: str, message: str) -> str:
    raise CatalogError(f"{where}: {message}")


def _load_jobs(data_dir: Path, skills: dict[str, Skill]) -> dict[str, Job]:
    doc = _read_json(data_dir / "jobs.json")
    jobs: dict[str, Job] = {}
    for entry in _entries(doc, "jobs", "jobs.json"):
        job_id = _field(entry, "id", str, "jobs.json entry")
        where = f"jobs.json job '{job_id}'"
        _check_id(job_id, where)
        if job_id == RESERVED_JOB_ID:
            raise CatalogError(
                f"{where}: id '{RESERVED_JOB_ID}' is reserved for pasted job descriptions"
            )
        if job_id in jobs:
            raise CatalogError(f"{where}: duplicate id")
        required: list[JobSkill] = []
        seen: set[str] = set()
        raw_required = entry.get("required")
        if not isinstance(raw_required, list) or not raw_required:
            raise CatalogError(f"{where}: 'required' must be a non-empty list")
        for item in raw_required:
            if not isinstance(item, dict):
                raise CatalogError(f"{where}: each required item must be an object")
            skill_id = _field(item, "skill_id", str, where)
            if skill_id not in skills:
                raise CatalogError(f"{where}: unknown skill '{skill_id}'")
            if skill_id in seen:
                raise CatalogError(f"{where}: duplicate skill '{skill_id}'")
            seen.add(skill_id)
            weight = item.get("weight")
            if (
                isinstance(weight, bool)
                or not isinstance(weight, int | float)
                or not math.isfinite(weight)
                or weight <= 0
            ):
                raise CatalogError(f"{where}: weight for '{skill_id}' must be a positive number")
            required.append(JobSkill(skill_id=skill_id, weight=float(weight)))
        total = math.fsum(r.weight for r in required)
        if abs(total - 1.0) > WEIGHT_SUM_TOLERANCE:
            raise CatalogError(f"{where}: weights sum to {total:.6f}, expected 1.0")
        jobs[job_id] = Job(
            id=job_id, title=_field(entry, "title", str, where), required=tuple(required)
        )
    return jobs


def _check_url(url: str, where: str) -> None:
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme != "https" or "." not in host or parts.username or parts.password:
        raise CatalogError(f"{where}: url must be https:// with a real hostname, got '{url}'")


def _load_resources(data_dir: Path, skills: dict[str, Skill]) -> tuple[Resource, ...]:
    doc = _read_json(data_dir / "resources.json")
    resources: list[Resource] = []
    seen: set[str] = set()
    for entry in _entries(doc, "resources", "resources.json"):
        resource_id = _field(entry, "id", str, "resources.json entry")
        where = f"resources.json resource '{resource_id}'"
        if resource_id in seen:
            raise CatalogError(f"{where}: duplicate id")
        seen.add(resource_id)
        _check_url(_field(entry, "url", str, where), where)
        covered = _str_list(entry, "skills", where, required=True)
        if not covered:
            raise CatalogError(f"{where}: 'skills' must not be empty")
        for skill_id in covered:
            if skill_id not in skills:
                raise CatalogError(f"{where}: unknown skill '{skill_id}'")
        level = _field(entry, "level", str, where)
        if level not in LEVELS:
            raise CatalogError(f"{where}: level must be one of {sorted(LEVELS)}")
        kind = _field(entry, "type", str, where)
        if kind not in RESOURCE_TYPES:
            raise CatalogError(f"{where}: type must be one of {sorted(RESOURCE_TYPES)}")
        try:
            verified = date.fromisoformat(_field(entry, "last_verified_at", str, where))
        except ValueError as exc:
            raise CatalogError(f"{where}: last_verified_at must be an ISO date") from exc
        resources.append(
            Resource(
                id=resource_id,
                title=_field(entry, "title", str, where),
                url=entry["url"],
                skills=covered,
                level=level,
                type=kind,
                last_verified_at=verified,
            )
        )
    return tuple(resources)


def load_catalog(data_dir: Path) -> Catalog:
    """Load and validate ``skills.json``, ``jobs.json`` and ``resources.json``."""
    skills, version = _load_skills(data_dir)
    jobs = _load_jobs(data_dir, skills)
    resources = _load_resources(data_dir, skills)
    return Catalog(skills=skills, jobs=jobs, resources=resources, taxonomy_version=version)
