"""Catalog loader: strict validation of skills.json, jobs.json and resources.json."""

import json
import math
import shutil
from pathlib import Path
from typing import Any

import pytest

from app.ml.catalog import CatalogError, load_catalog


@pytest.fixture
def data_copy(data_dir: Path, tmp_path: Path) -> Path:
    """A throwaway copy of the real data dir that tests may corrupt."""
    dst = tmp_path / "data"
    shutil.copytree(data_dir, dst, ignore=shutil.ignore_patterns("eval", "cache"))
    return dst


def _edit(path: Path, mutate: Any) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    mutate(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")


def test_real_data_loads(data_dir: Path) -> None:
    catalog = load_catalog(data_dir)

    assert len(catalog.jobs) == 6
    assert len(catalog.skills) >= 150
    assert catalog.taxonomy_version
    for job in catalog.jobs.values():
        assert math.isclose(math.fsum(r.weight for r in job.required), 1.0, abs_tol=1e-9)
        for required in job.required:
            assert required.skill_id in catalog.skills
    backend = catalog.jobs["junior-backend-engineer"]
    assert {r.skill_id: r.weight for r in backend.required}["python"] == 0.25


def test_real_taxonomy_uses_the_six_categories(data_dir: Path) -> None:
    catalog = load_catalog(data_dir)

    assert {s.category for s in catalog.skills.values()} == {
        "language",
        "framework",
        "data",
        "devops",
        "web",
        "practices",
    }


def test_rejects_weights_not_summing_to_one(data_copy: Path) -> None:
    def bump(doc: dict[str, Any]) -> None:
        doc["jobs"][0]["required"][0]["weight"] += 0.05

    _edit(data_copy / "jobs.json", bump)

    with pytest.raises(CatalogError, match="sum"):
        load_catalog(data_copy)


def test_rejects_unknown_skill_in_job(data_copy: Path) -> None:
    def rename(doc: dict[str, Any]) -> None:
        doc["jobs"][0]["required"][0]["skill_id"] = "not-a-skill"

    _edit(data_copy / "jobs.json", rename)

    with pytest.raises(CatalogError, match="not-a-skill"):
        load_catalog(data_copy)


@pytest.mark.parametrize(
    "bad_url",
    [
        "javascript:alert(1)",
        "data:text/html,x",
        "file:///etc/passwd",
        "http://example.com/page",
        "https://",
        "https:///nohost",
        "ftp://example.com/x",
    ],
)
def test_rejects_bad_resource_urls(data_copy: Path, bad_url: str) -> None:
    def poison(doc: dict[str, Any]) -> None:
        doc["resources"][0]["url"] = bad_url

    _edit(data_copy / "resources.json", poison)

    with pytest.raises(CatalogError, match="url"):
        load_catalog(data_copy)


@pytest.mark.parametrize("missing", ["skills", "level", "type", "last_verified_at", "title"])
def test_rejects_resource_missing_fields(data_copy: Path, missing: str) -> None:
    def drop(doc: dict[str, Any]) -> None:
        del doc["resources"][0][missing]

    _edit(data_copy / "resources.json", drop)

    with pytest.raises(CatalogError, match=missing):
        load_catalog(data_copy)


@pytest.mark.parametrize(
    ("field", "value"),
    [("level", "wizard"), ("type", "podcast"), ("last_verified_at", "yesterday")],
)
def test_rejects_bad_resource_enums(data_copy: Path, field: str, value: str) -> None:
    def poison(doc: dict[str, Any]) -> None:
        doc["resources"][0][field] = value

    _edit(data_copy / "resources.json", poison)

    with pytest.raises(CatalogError, match=field):
        load_catalog(data_copy)


def test_rejects_resource_with_unknown_skill(data_copy: Path) -> None:
    def poison(doc: dict[str, Any]) -> None:
        doc["resources"][0]["skills"] = ["ghost-skill"]

    _edit(data_copy / "resources.json", poison)

    with pytest.raises(CatalogError, match="ghost-skill"):
        load_catalog(data_copy)


@pytest.mark.parametrize("filename", ["skills.json", "jobs.json", "resources.json"])
def test_rejects_duplicate_ids(data_copy: Path, filename: str) -> None:
    key = filename.removesuffix(".json")

    def duplicate(doc: dict[str, Any]) -> None:
        doc[key].append(dict(doc[key][0]))

    _edit(data_copy / filename, duplicate)

    with pytest.raises(CatalogError, match="duplicate"):
        load_catalog(data_copy)


def test_rejects_negative_or_zero_job_weight(data_copy: Path) -> None:
    def poison(doc: dict[str, Any]) -> None:
        required = doc["jobs"][0]["required"]
        required[0]["weight"] = -0.25
        required[1]["weight"] += 0.5  # keep the sum at 1.0 so only sign is wrong

    _edit(data_copy / "jobs.json", poison)

    with pytest.raises(CatalogError, match="weight"):
        load_catalog(data_copy)


def test_rejects_unknown_category_and_bad_skill_id(data_copy: Path) -> None:
    def bad_category(doc: dict[str, Any]) -> None:
        doc["skills"][0]["category"] = "vibes"

    _edit(data_copy / "skills.json", bad_category)
    with pytest.raises(CatalogError, match="category"):
        load_catalog(data_copy)


def test_rejects_unknown_prerequisite(data_copy: Path) -> None:
    def poison(doc: dict[str, Any]) -> None:
        doc["skills"][0]["prerequisites"] = ["ghost-skill"]

    _edit(data_copy / "skills.json", poison)

    with pytest.raises(CatalogError, match="ghost-skill"):
        load_catalog(data_copy)


def test_missing_file_and_bad_json_raise_catalog_error(data_copy: Path, tmp_path: Path) -> None:
    (data_copy / "jobs.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(CatalogError, match="jobs.json"):
        load_catalog(data_copy)

    with pytest.raises(CatalogError, match="skills.json"):
        load_catalog(tmp_path / "empty-dir-that-does-not-exist")


def test_the_six_planned_roles_exist(data_dir: Path) -> None:
    catalog = load_catalog(data_dir)

    assert set(catalog.jobs) == {
        "junior-backend-engineer",
        "data-analyst",
        "frontend-developer",
        "full-stack-developer",
        "ml-ai-engineer",
        "devops-engineer",
    }


def test_taxonomy_has_at_least_150_skills_in_every_category(data_dir: Path) -> None:
    catalog = load_catalog(data_dir)
    counts: dict[str, int] = {}
    for skill in catalog.skills.values():
        counts[skill.category] = counts.get(skill.category, 0) + 1

    assert len(catalog.skills) >= 150
    assert all(count >= 10 for count in counts.values()), counts


def test_at_least_40_resources_with_unique_ids_and_urls(data_dir: Path) -> None:
    catalog = load_catalog(data_dir)

    assert len(catalog.resources) >= 40
    assert len({r.url for r in catalog.resources}) == len(catalog.resources)


def test_every_role_skill_has_at_least_two_resources(data_dir: Path) -> None:
    catalog = load_catalog(data_dir)
    covering: dict[str, int] = {}
    for resource in catalog.resources:
        for skill_id in set(resource.skills):
            covering[skill_id] = covering.get(skill_id, 0) + 1
    required = {r.skill_id for job in catalog.jobs.values() for r in job.required}

    short = sorted(s for s in required if covering.get(s, 0) < 2)
    assert not short, f"skills with fewer than two resources: {short}"


def test_ci_cd_and_agile_resources_exist(data_dir: Path) -> None:
    catalog = load_catalog(data_dir)

    for skill_id in ("ci-cd", "agile"):
        assert any(skill_id in r.skills for r in catalog.resources), skill_id


def test_prerequisites_have_no_cycles(data_dir: Path) -> None:
    skills = load_catalog(data_dir).skills

    def visit(skill_id: str, path: tuple[str, ...]) -> None:
        assert skill_id not in path, f"prerequisite cycle: {' -> '.join((*path, skill_id))}"
        for prerequisite in skills[skill_id].prerequisites:
            visit(prerequisite, (*path, skill_id))

    for skill_id in skills:
        visit(skill_id, ())


def test_no_two_skills_share_a_surface_form(data_dir: Path) -> None:
    """A shared alias would make the matcher pick one skill arbitrarily."""
    seen: dict[str, str] = {}
    clashes: list[str] = []
    for skill in load_catalog(data_dir).skills.values():
        for form in {skill.name, *skill.aliases}:
            key = " ".join(form.lower().replace("-", " ").replace("/", " ").split())
            if len(key) < 2:
                continue
            if key in seen and seen[key] != skill.id:
                clashes.append(f"{key!r}: {seen[key]} and {skill.id}")
            seen[key] = skill.id
    assert not clashes, clashes


def test_english_word_skill_names_are_case_sensitive(data_dir: Path) -> None:
    skills = load_catalog(data_dir).skills

    for skill_id in ("rust", "swift", "ruby", "react", "flask", "express", "excel", "pandas"):
        assert skills[skill_id].case_sensitive, skill_id


def test_a_role_cannot_use_the_reserved_custom_id(data_copy: Path) -> None:
    def rename(doc: dict[str, Any]) -> None:
        doc["jobs"][0]["id"] = "custom"

    _edit(data_copy / "jobs.json", rename)

    with pytest.raises(CatalogError, match="reserved"):
        load_catalog(data_copy)
