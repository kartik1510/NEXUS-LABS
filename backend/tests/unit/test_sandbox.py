"""Untrusted files are parsed in a separate process with a memory limit and a deadline."""

from __future__ import annotations

import importlib
import os
import resource
import sys
import threading
import time
from collections.abc import Iterator

import pytest

from app.parsing.resume import ParsedResume, ParseError, parse_resume
from app.parsing.sandbox import ParserSandbox
from tests.files import make_docx, make_pdf, make_pdf_inflate_bomb, make_zip

HELPER = "tests.unit.sandbox_helpers:behave"


def pdf_marked(marker: str = "") -> bytes:
    """Bytes the sandbox accepts as a PDF (it only checks the magic number before the worker)."""
    return b"%PDF-1.4 " + marker.encode()


@pytest.fixture
def scripted() -> Iterator[ParserSandbox]:
    sandbox = ParserSandbox(target=HELPER, timeout_seconds=3.0, memory_limit_mb=512)
    yield sandbox
    sandbox.close()


@pytest.fixture
def real() -> Iterator[ParserSandbox]:
    sandbox = ParserSandbox(memory_limit_mb=1024, timeout_seconds=30.0)
    yield sandbox
    sandbox.close()


def error_code(sandbox: ParserSandbox, data: bytes) -> str:
    with pytest.raises(ParseError) as failure:
        sandbox.parse(data)
    return failure.value.code


def pid_of(sandbox: ParserSandbox, marker: str = "") -> int:
    return int(sandbox.parse(pdf_marked(marker)).text)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


# --- it parses what the in-process parser parses ---------------------------------------------


def test_a_pdf_parses_to_the_same_result_as_in_process(real: ParserSandbox) -> None:
    data = make_pdf(["Skills: Python, SQL and Docker", "Page two: Git"])

    assert real.parse(data) == parse_resume(data)


def test_a_docx_parses_to_the_same_result_as_in_process(real: ParserSandbox) -> None:
    data = make_docx(["Summary line"], table=[["Skills", "Python | SQL"]])

    assert real.parse(data) == parse_resume(data)


def test_parse_errors_keep_their_codes(real: ParserSandbox) -> None:
    assert error_code(real, make_zip({"word/document.xml": b"<not xml"})) == "corrupt_file"
    assert error_code(real, make_pdf(["x"] * 41)) == "too_many_pages"


def test_wrong_files_are_refused_without_starting_a_worker(real: ParserSandbox) -> None:
    assert error_code(real, b"hello") == "unsupported_format"
    assert error_code(real, b"%PDF-" + b"0" * (10 * 1024 * 1024 + 1)) == "file_too_large"
    assert real.pid is None


def test_the_worker_is_not_started_until_a_file_needs_it(real: ParserSandbox) -> None:
    assert real.pid is None
    real.parse(make_pdf(["Python"]))
    assert real.pid is not None


# --- the worker is a different, small process ------------------------------------------------


def test_the_worker_is_another_process(scripted: ParserSandbox) -> None:
    assert pid_of(scripted) != os.getpid()


def test_the_worker_does_not_load_the_web_app_or_the_models(scripted: ParserSandbox) -> None:
    # The premise: this process has them loaded, as the API process does. A forked worker would
    # inherit them (and their memory); a spawned one starts clean.
    for name in ("numpy", "sqlalchemy", "fastapi", "starlette"):
        importlib.import_module(name)
        assert name in sys.modules

    assert scripted.parse(pdf_marked("MODULES")).text == ""


# --- when the parser misbehaves, the API does not -----------------------------------------------


def test_a_parser_that_refuses_keeps_its_code(scripted: ParserSandbox) -> None:
    assert error_code(scripted, pdf_marked("REFUSE")) == "no_text_layer"


def test_an_unexpected_error_inside_the_parser_is_a_clean_corrupt_file(
    scripted: ParserSandbox,
) -> None:
    with pytest.raises(ParseError) as failure:
        scripted.parse(pdf_marked("BOOM"))

    assert failure.value.code == "corrupt_file"
    assert "CANARY-SECRET" not in str(failure.value)
    assert failure.value.__cause__ is None


def test_a_worker_that_dies_is_replaced(scripted: ParserSandbox) -> None:
    first = pid_of(scripted)

    assert error_code(scripted, pdf_marked("CRASH")) == "corrupt_file"
    second = pid_of(scripted)

    assert second != first
    assert pid_of(scripted) == second  # and the replacement is kept


def test_a_parse_that_takes_too_long_is_stopped_and_the_worker_replaced(
    scripted: ParserSandbox,
) -> None:
    first = pid_of(scripted)

    started = time.perf_counter()
    code = error_code(scripted, pdf_marked("SLEEP"))
    elapsed = time.perf_counter() - started

    assert code == "corrupt_file"
    assert elapsed < 10  # the deadline is 3 s; the worker was not left to sleep for a minute
    assert not alive(first)
    assert pid_of(scripted) != first


def test_the_worker_is_replaced_after_a_number_of_files() -> None:
    sandbox = ParserSandbox(target=HELPER, timeout_seconds=5.0, recycle_after=2)
    try:
        pids = [pid_of(sandbox) for _ in range(5)]
    finally:
        sandbox.close()

    assert pids[0] == pids[1]
    assert pids[2] == pids[3]
    assert pids[1] != pids[2]
    assert pids[4] != pids[3]


def test_closing_ends_the_worker_and_a_later_file_starts_a_new_one(scripted: ParserSandbox) -> None:
    first = pid_of(scripted)

    scripted.close()
    scripted.close()  # closing twice is fine

    assert not alive(first)
    assert pid_of(scripted) != first


def test_files_arriving_together_are_all_parsed() -> None:
    sandbox = ParserSandbox(target=HELPER, timeout_seconds=10.0)
    results: list[ParsedResume | BaseException] = []

    def work() -> None:
        try:
            results.append(sandbox.parse(pdf_marked()))
        except BaseException as exc:  # noqa: BLE001 - the test reports whatever happened
            results.append(exc)

    threads = [threading.Thread(target=work) for _ in range(8)]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
    finally:
        sandbox.close()

    assert len(results) == 8
    assert all(isinstance(result, ParsedResume) for result in results)


# --- the point of it: a decompression bomb costs the worker, not the API --------------------


def test_a_decompression_bomb_is_refused_by_the_memory_limit() -> None:
    sandbox = ParserSandbox(memory_limit_mb=300, timeout_seconds=60.0)
    bomb = make_pdf_inflate_bomb(inflated_mb=600)  # ~600 KB on the wire, 600 MB when inflated
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    try:
        code = error_code(sandbox, bomb)
        # The worker recovers: the next, ordinary file parses.
        recovered = sandbox.parse(make_pdf(["Skills: Python"]))
    finally:
        sandbox.close()
    after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024

    assert len(bomb) < 2 * 1024 * 1024
    assert code == "corrupt_file"
    assert "Python" in recovered.text
    assert after - before < 150, "the bomb's memory must have been spent in the worker"
