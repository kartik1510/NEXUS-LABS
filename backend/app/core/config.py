"""Runtime settings, read from environment variables (and an optional .env file)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repository root is three levels above this file's folder.
_DEFAULT_DATA_DIR = Path(__file__).resolve().parents[3] / "data"


class Settings(BaseSettings):
    """Every key here must also appear in ``.env.example`` (checked by a test)."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str = "sqlite:///./skillbridge.db"
    data_dir: Path = _DEFAULT_DATA_DIR
    matcher_mode: Literal["keyword", "hybrid"] = "keyword"
    resume_ttl_hours: int = Field(default=24, gt=0)
    semantic_threshold: float = Field(default=0.72, ge=0.0, le=1.0)
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    log_level: str = "INFO"
    # The parser worker that reads uploaded files (see app/parsing/sandbox.py): the memory its
    # address space may use, and how long one file may take before the worker is killed.
    parser_memory_limit_mb: int = Field(default=1024, ge=128)
    parser_timeout_seconds: float = Field(default=30.0, gt=0)
    # Comma-separated browser origins allowed to call the API (no wildcard; see threat model).
    cors_origins: str = "http://127.0.0.1:3000,http://localhost:3000"
    # Accounts (Phase D). Off by default: with this false the app behaves exactly as it did
    # before accounts existed, and any result id still reads its result.
    enable_auth: bool = False
    session_ttl_hours: int = Field(default=24, gt=0)
    # PBKDF2 rounds. The default is the OWASP figure for PBKDF2-HMAC-SHA256; lower it only in
    # tests, where a thousand rounds is plenty.
    password_iterations: int = Field(default=600_000, gt=0)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
