"""Static checks on the deployment files. Docker itself is not needed to run these."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.core.config import Settings

ROOT = Path(__file__).resolve().parents[3]


def load_yaml(relative: str) -> Any:
    return yaml.safe_load((ROOT / relative).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    return load_yaml("docker-compose.yml")  # type: ignore[no-any-return]


def test_compose_defines_the_three_services(compose: dict[str, Any]) -> None:
    assert set(compose["services"]) == {"db", "api", "web"}
    assert compose["services"]["db"]["image"].startswith("postgres:16")


def test_every_published_port_is_bound_to_loopback(compose: dict[str, Any]) -> None:
    published = [
        str(port) for service in compose["services"].values() for port in service.get("ports", [])
    ]

    assert published, "api and web should be reachable from the host"
    assert all(port.startswith("127.0.0.1:") for port in published), published


def test_the_database_is_not_published_at_all(compose: dict[str, Any]) -> None:
    assert "ports" not in compose["services"]["db"]


def test_api_waits_for_a_healthy_database_and_uses_postgres(compose: dict[str, Any]) -> None:
    api = compose["services"]["api"]

    assert api["depends_on"]["db"]["condition"] == "service_healthy"
    assert api["environment"]["DATABASE_URL"].startswith("postgresql+psycopg://")
    assert "@db:5432/" in api["environment"]["DATABASE_URL"]
    assert "healthcheck" in compose["services"]["db"]
    assert "healthcheck" in api


def test_containers_drop_privileges(compose: dict[str, Any]) -> None:
    for name in ("api", "web"):
        service = compose["services"][name]
        assert service["cap_drop"] == ["ALL"], name
        assert "no-new-privileges:true" in service["security_opt"], name


def test_the_browser_facing_api_url_and_cors_origin_follow_the_published_ports(
    compose: dict[str, Any],
) -> None:
    web_args = compose["services"]["web"]["build"]["args"]
    api_env = compose["services"]["api"]["environment"]

    assert "127.0.0.1:${API_PORT:-8000}" in web_args["NEXT_PUBLIC_API_BASE"]
    assert "http://127.0.0.1:${WEB_PORT:-3000}" in api_env["CORS_ORIGINS"]


@pytest.mark.parametrize("dockerfile", ["backend/Dockerfile", "frontend/Dockerfile"])
def test_images_run_as_a_non_root_user(dockerfile: str) -> None:
    text = (ROOT / dockerfile).read_text(encoding="utf-8")
    users = re.findall(r"^USER\s+(\S+)", text, flags=re.MULTILINE)

    assert users, f"{dockerfile} never switches user"
    assert users[-1] not in {"root", "0"}


@pytest.mark.parametrize("dockerfile", ["backend/Dockerfile", "frontend/Dockerfile"])
def test_images_use_pinned_major_versions_not_latest(dockerfile: str) -> None:
    text = (ROOT / dockerfile).read_text(encoding="utf-8")
    images = re.findall(r"^FROM\s+(\S+)", text, flags=re.MULTILINE)

    assert images
    assert not any(image.endswith(":latest") or ":" not in image for image in images), images


def test_dockerignore_keeps_secrets_and_dependencies_out_of_the_build_context() -> None:
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()

    for pattern in (".env", "**/node_modules", "**/.venv", ".git"):
        assert pattern in lines, pattern


def test_env_example_lists_every_setting_and_the_compose_variables() -> None:
    keys = set(
        re.findall(r"^([A-Z][A-Z0-9_]*)=", (ROOT / ".env.example").read_text(), flags=re.MULTILINE)
    )

    assert {name.upper() for name in Settings.model_fields} <= keys
    assert {"API_PORT", "WEB_PORT", "POSTGRES_PASSWORD"} <= keys


def test_ci_workflow_runs_lint_tests_eval_and_the_frontend_checks() -> None:
    workflow = load_yaml(".github/workflows/ci.yml")
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert {"backend", "frontend", "api-types", "compose", "e2e"} <= set(workflow["jobs"])
    for command in (
        "make lint",
        "make test",
        "make eval",
        "npm run lint",
        "npm test",
        "npm run build",
    ):
        assert command in text, command
    assert "npm run typecheck" in text
    assert "check:api-types" in text
    assert "playwright test" in text
    assert workflow["permissions"] == {"contents": "read"}


def test_required_docs_exist_and_the_threat_model_has_a_pre_exposure_checklist() -> None:
    for name in ("architecture.md", "requirements.md", "threat_model.md", "ml_evaluation.md"):
        assert (ROOT / "docs" / name).is_file(), name

    threat_model = (ROOT / "docs" / "threat_model.md").read_text(encoding="utf-8")
    assert "Pre-exposure checklist" in threat_model
    assert "- [ ]" in threat_model
    assert "Next.js" in threat_model  # the known-advisories note


def test_the_api_image_always_includes_the_semantic_model(compose: dict[str, Any]) -> None:
    dockerfile = (ROOT / "backend/Dockerfile").read_text(encoding="utf-8")
    api = compose["services"]["api"]

    assert "ARG SEMANTIC" not in dockerfile
    assert "SEMANTIC" not in api["build"].get("args", {})
    assert "MATCHER_MODE" not in api["environment"]
    assert "RUN python -m scripts.download_model" in dockerfile
    # The model is downloaded as the unprivileged runtime user, after USER, so its cache is theirs.
    assert dockerfile.index("USER nexuslabs") < dockerfile.index("scripts.download_model")
    assert api["environment"]["HF_HUB_OFFLINE"] == "${HF_HUB_OFFLINE:-1}"


def test_the_semantic_packages_are_installed_with_the_app_not_as_an_extra() -> None:
    project = tomllib.loads((ROOT / "backend/pyproject.toml").read_text(encoding="utf-8"))
    required = {re.split(r"[<>=\[]", d)[0] for d in project["project"]["dependencies"]}

    assert {"sentence-transformers", "torch", "numpy"} <= required
    assert "semantic" not in project["project"].get("optional-dependencies", {})


def test_every_ci_action_is_pinned_to_a_full_commit_sha() -> None:
    """A tag such as @v4 can be silently repointed by the action's owner (supply-chain risk)."""
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)", text, flags=re.MULTILINE)

    assert uses
    unpinned = [u for u in uses if not re.search(r"@[0-9a-f]{40}$", u)]
    assert not unpinned, unpinned


def test_the_uv_image_is_pinned_to_one_exact_version() -> None:
    # A floating tag such as `uv:0.5` lets two builds of the same commit use different tools.
    text = (ROOT / "backend/Dockerfile").read_text(encoding="utf-8")
    tags = re.findall(r"astral-sh/uv:(\S+)", text)

    assert tags, "the Dockerfile no longer copies uv from its image"
    assert all(re.fullmatch(r"\d+\.\d+\.\d+", tag) for tag in tags), tags
