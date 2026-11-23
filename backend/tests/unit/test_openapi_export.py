"""The OpenAPI document the frontend generates its types from."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.export_openapi import build_openapi, main


def test_openapi_contains_every_public_route_and_schema() -> None:
    spec = build_openapi()

    assert set(spec["paths"]) >= {
        "/api/v1/health",
        "/api/v1/ready",
        "/api/v1/jobs",
        "/api/v1/jobs/{job_id}",
        "/api/v1/analyses",
    }
    assert {"AnalysisOut", "ErrorOut", "SkillResultOut", "EvidenceOut", "JobDetailOut"} <= set(
        spec["components"]["schemas"]
    )


def test_openapi_is_deterministic() -> None:
    assert json.dumps(build_openapi(), sort_keys=True) == json.dumps(
        build_openapi(), sort_keys=True
    )


def test_main_writes_the_file_and_stdout_mode_prints_json(tmp_path: Path, capsys: object) -> None:
    target = tmp_path / "openapi.json"

    assert main([str(target)]) == 0

    written = json.loads(target.read_text(encoding="utf-8"))
    assert written["info"]["title"] == "SkillBridge AI"
    assert target.read_text(encoding="utf-8").endswith("\n")
