"""Core: settings, error codes and the logging filter that keeps resume text out of logs."""

import io
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import DEFAULT_MESSAGES, STATUS_BY_CODE, TRANSPORT_STATUS, AppError
from app.core.logging import (
    MAX_LOG_MESSAGE_CHARS,
    REDACTED,
    SensitiveKeyFilter,
    configure_logging,
    redact,
)

NINE_CODES = {
    "unsupported_format",
    "file_too_large",
    "too_many_pages",
    "no_text_layer",
    "corrupt_file",
    "unknown_job",
    "model_unavailable",
    "not_found",
    "expired",
}
CANARY = "CANARY-resume-text-7f3a"


def test_status_map_covers_exactly_the_nine_codes_with_the_planned_statuses() -> None:
    assert set(STATUS_BY_CODE) == NINE_CODES
    assert set(DEFAULT_MESSAGES) == NINE_CODES
    assert STATUS_BY_CODE == {
        "unsupported_format": 415,
        "file_too_large": 413,
        "too_many_pages": 422,
        "no_text_layer": 422,
        "corrupt_file": 422,
        "unknown_job": 404,
        "model_unavailable": 503,
        "not_found": 404,
        "expired": 410,
    }


def test_app_error_defaults() -> None:
    error = AppError("not_found")

    assert error.code == "not_found"
    assert error.status_code == 404
    assert error.message == DEFAULT_MESSAGES["not_found"]
    assert str(error) == error.message


def test_app_error_overrides_message_and_status() -> None:
    error = AppError("unknown_job", "No skills found in that description.", status_code=422)

    assert (error.message, error.status_code) == ("No skills found in that description.", 422)


def test_app_error_rejects_unknown_codes() -> None:
    with pytest.raises(ValueError, match="not-a-code"):
        AppError("not-a-code")


def test_settings_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.matcher_mode == "keyword"
    assert settings.resume_ttl_hours == 24
    assert settings.embedding_model == "BAAI/bge-small-en-v1.5"
    assert (settings.data_dir / "skills.json").is_file()


def test_settings_read_the_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("MATCHER_MODE", "hybrid")
    monkeypatch.setenv("RESUME_TTL_HOURS", "6")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    settings = Settings(_env_file=None)

    assert (settings.matcher_mode, settings.resume_ttl_hours, settings.data_dir) == (
        "hybrid",
        6,
        tmp_path,
    )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MATCHER_MODE", "magic"),
        ("RESUME_TTL_HOURS", "0"),
        ("SEMANTIC_THRESHOLD", "1.5"),
        ("SEMANTIC_THRESHOLD", "-0.1"),
    ],
)
def test_settings_reject_invalid_values(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_get_settings_is_cached() -> None:
    get_settings.cache_clear()

    assert get_settings() is get_settings()
    get_settings.cache_clear()


def test_redact_handles_case_nesting_and_collections() -> None:
    value = {"Resume": CANARY, "ok": 1, "outer": {"PAYLOAD": CANARY}, "rows": [{"resume": CANARY}]}

    cleaned = redact(value)

    assert cleaned == {
        "Resume": REDACTED,
        "ok": 1,
        "outer": {"PAYLOAD": REDACTED},
        "rows": [{"resume": REDACTED}],
    }
    assert CANARY not in repr(cleaned)
    assert CANARY in repr(value)  # the original is not mutated


@pytest.fixture
def captured() -> Iterator[tuple[logging.Logger, io.StringIO]]:
    """A private logger whose handler uses the filter, writing to a buffer."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(SensitiveKeyFilter())
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger = logging.getLogger("test.sensitive.filter")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    yield logger, stream
    logger.handlers = []


def test_filter_redacts_resume_and_payload_in_extra(
    captured: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = captured
    seen: list[logging.LogRecord] = []
    handler = logger.handlers[0]
    handler.addFilter(lambda record: seen.append(record) or True)

    logger.info("analysis finished", extra={"resume": CANARY, "payload": CANARY, "job": "x"})

    record = seen[0]
    assert record.__dict__["resume"] == REDACTED
    assert record.__dict__["payload"] == REDACTED
    assert record.__dict__["job"] == "x"
    assert CANARY not in stream.getvalue()


def test_filter_redacts_dict_arguments_and_dict_messages(
    captured: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = captured

    logger.info("body=%s", {"payload": CANARY})
    logger.info("named=%(resume)s", {"resume": CANARY})
    logger.info({"resume": CANARY})

    output = stream.getvalue()
    assert CANARY not in output
    assert output.count(REDACTED) == 3


def test_very_long_messages_are_truncated(captured: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = captured

    logger.info("x" * (MAX_LOG_MESSAGE_CHARS * 3))

    assert len(stream.getvalue()) < MAX_LOG_MESSAGE_CHARS + 200
    assert "truncated" in stream.getvalue()


def test_configure_logging_installs_the_filter_on_the_root_handler() -> None:
    stream = io.StringIO()
    handler = configure_logging("DEBUG", stream=stream)
    try:
        logging.getLogger("app.anything").info("with extra", extra={"resume": CANARY})
        logging.getLogger("other.lib").warning("with dict %s", {"payload": CANARY})
    finally:
        logging.getLogger().removeHandler(handler)

    assert CANARY not in stream.getvalue()
    assert "with extra" in stream.getvalue()
    assert REDACTED in stream.getvalue()


def test_configure_logging_is_idempotent_and_validates_the_level() -> None:
    first = configure_logging("INFO", stream=io.StringIO())
    second = configure_logging("INFO", stream=io.StringIO())
    try:
        ours = [h for h in logging.getLogger().handlers if h.get_name() == first.get_name()]
        assert ours == [second]
        with pytest.raises(ValueError, match="log level"):
            configure_logging("LOUD")
    finally:
        logging.getLogger().removeHandler(second)


def test_transport_codes_are_separate_from_the_nine_domain_codes() -> None:
    # The nine domain codes are fixed; the transport codes are for everything else (a malformed
    # request, a failure, a service that is not ready, and the account errors).
    assert set(TRANSPORT_STATUS) >= {"invalid_request", "internal_error", "not_ready"}
    assert set(TRANSPORT_STATUS) == {
        "invalid_request",
        "internal_error",
        "not_ready",
        "unauthorized",
        "forbidden",
        "conflict",
        "too_many_attempts",
    }
    assert not set(TRANSPORT_STATUS) & set(STATUS_BY_CODE)
    assert AppError("invalid_request").status_code == 422
    assert AppError("internal_error").status_code == 500
    assert AppError("not_ready").status_code == 503
    assert AppError("unauthorized").status_code == 401
    assert AppError("forbidden").status_code == 403
    assert AppError("conflict").status_code == 409
    assert AppError("too_many_attempts").status_code == 429
    assert all(AppError(code).message for code in TRANSPORT_STATUS)


def test_cors_origins_are_a_comma_separated_allow_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://127.0.0.1:3100, http://localhost:3100 ,")

    settings = Settings(_env_file=None)

    assert settings.cors_origin_list == ["http://127.0.0.1:3100", "http://localhost:3100"]
    assert "*" not in Settings(_env_file=None, cors_origins="").cors_origin_list


@pytest.mark.parametrize("name", ["pdfminer", "pdfminer.psparser", "pdfplumber", "docx", "PIL"])
def test_parsing_libraries_are_capped_at_warning_even_when_debugging(name: str) -> None:
    """pdfminer logs raw content-stream text at DEBUG, which would put resume text in logs."""
    handler = configure_logging("DEBUG", stream=io.StringIO())
    try:
        assert logging.getLogger(name).getEffectiveLevel() >= logging.WARNING
        assert logging.getLogger("app.anything").getEffectiveLevel() == logging.DEBUG
    finally:
        logging.getLogger().removeHandler(handler)


def test_the_default_semantic_threshold_is_the_one_chosen_on_the_dev_split() -> None:
    """The shipped default must be the threshold recorded by the dev-split sweep, not a guess."""
    import json
    from pathlib import Path

    recorded = json.loads(
        (Path(__file__).resolve().parents[3] / "data/eval/results/sweep.json").read_text()
    )

    assert recorded["split"] == "dev"
    assert Settings(_env_file=None).semantic_threshold == recorded["chosen_threshold"]
