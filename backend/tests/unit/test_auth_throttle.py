"""Sign-in does the same work for every name and cannot be guessed at without limit."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import AppError
from app.db.session import create_all_for_tests, make_engine, make_session_factory
from app.services.auth_service import (
    LOGIN_WINDOW,
    MAX_FAILED_LOGINS,
    MAX_REGISTRATIONS,
    REGISTER_WINDOW,
    AuthService,
)
from app.services.throttle import AttemptLimiter

ITERATIONS = 1_000
PASSWORD = "correct horse battery"
WRONG = "not the password"


class Clock:
    def __init__(self) -> None:
        self.value = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.value


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    engine = make_engine("sqlite://")
    create_all_for_tests(engine)
    return make_session_factory(engine)


@pytest.fixture
def auth(session_factory: sessionmaker[Session], clock: Clock) -> AuthService:
    return AuthService(session_factory, password_iterations=ITERATIONS, now=clock)


def failed_login(auth: AuthService, name: str, password: str = WRONG) -> str:
    with pytest.raises(AppError) as failure:
        auth.login(name, password)
    return failure.value.code


@pytest.fixture
def pbkdf2_calls(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    real = hashlib.pbkdf2_hmac

    def counting(*args: object, **kwargs: object) -> bytes:
        calls.append(1)
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(hashlib, "pbkdf2_hmac", counting)
    return calls


# --- the same work for every name, so the response time says nothing about who exists --------


def test_an_unknown_name_costs_one_password_hash_like_a_known_one(
    auth: AuthService, pbkdf2_calls: list[int]
) -> None:
    auth.register("jane", PASSWORD)

    pbkdf2_calls.clear()
    failed_login(auth, "jane")
    known = len(pbkdf2_calls)
    pbkdf2_calls.clear()
    failed_login(auth, "nobody")
    unknown = len(pbkdf2_calls)

    assert known == 1
    assert unknown == known


# --- limiting guesses -------------------------------------------------------------------------


def test_the_attempt_after_the_limit_is_refused(auth: AuthService) -> None:
    auth.register("jane", PASSWORD)

    codes = [failed_login(auth, "jane") for _ in range(MAX_FAILED_LOGINS)]

    assert codes == ["unauthorized"] * MAX_FAILED_LOGINS
    assert failed_login(auth, "jane") == "too_many_attempts"


def test_even_the_right_password_is_refused_while_locked(auth: AuthService) -> None:
    auth.register("jane", PASSWORD)
    for _ in range(MAX_FAILED_LOGINS):
        failed_login(auth, "jane")

    assert failed_login(auth, "jane", PASSWORD) == "too_many_attempts"


def test_a_refused_attempt_does_no_password_hashing(
    auth: AuthService, pbkdf2_calls: list[int]
) -> None:
    auth.register("jane", PASSWORD)
    for _ in range(MAX_FAILED_LOGINS):
        failed_login(auth, "jane")

    pbkdf2_calls.clear()
    failed_login(auth, "jane")

    assert pbkdf2_calls == []


def test_the_lock_lifts_once_the_window_has_passed(auth: AuthService, clock: Clock) -> None:
    auth.register("jane", PASSWORD)
    for _ in range(MAX_FAILED_LOGINS):
        failed_login(auth, "jane")

    clock.value += LOGIN_WINDOW + timedelta(seconds=1)

    user, token = auth.login("jane", PASSWORD)
    assert user.username == "jane"
    assert token


def test_names_that_do_not_exist_are_limited_the_same_way(auth: AuthService) -> None:
    codes = [failed_login(auth, "nobody") for _ in range(MAX_FAILED_LOGINS + 1)]

    assert codes[-1] == "too_many_attempts"
    assert set(codes[:-1]) == {"unauthorized"}


def test_the_limit_is_kept_per_name(auth: AuthService) -> None:
    auth.register("jane", PASSWORD)
    auth.register("omar", PASSWORD)
    for _ in range(MAX_FAILED_LOGINS):
        failed_login(auth, "jane")

    assert auth.login("omar", PASSWORD)[0].username == "omar"


def test_the_name_is_compared_the_way_it_is_stored(auth: AuthService) -> None:
    auth.register("jane", PASSWORD)
    for _ in range(MAX_FAILED_LOGINS):
        failed_login(auth, "  JANE ")

    assert failed_login(auth, "jane") == "too_many_attempts"


def test_a_good_sign_in_clears_the_failures(auth: AuthService) -> None:
    auth.register("jane", PASSWORD)
    for _ in range(MAX_FAILED_LOGINS - 1):
        failed_login(auth, "jane")
    auth.login("jane", PASSWORD)

    codes = [failed_login(auth, "jane") for _ in range(MAX_FAILED_LOGINS)]

    assert set(codes) == {"unauthorized"}


def test_registering_is_limited_overall(auth: AuthService, clock: Clock) -> None:
    for index in range(MAX_REGISTRATIONS):
        auth.register(f"user{index:03d}", PASSWORD)

    with pytest.raises(AppError) as failure:
        auth.register("one-too-many", PASSWORD)
    assert failure.value.code == "too_many_attempts"

    clock.value += REGISTER_WINDOW + timedelta(seconds=1)
    assert auth.register("one-too-many", PASSWORD)[0].username == "one-too-many"


# --- the limiter itself -----------------------------------------------------------------------


def test_the_limiter_remembers_a_bounded_number_of_names(clock: Clock) -> None:
    limiter = AttemptLimiter(limit=3, window=timedelta(minutes=15), now=clock, max_keys=100)

    for index in range(1_000):
        limiter.record(f"name-{index}")

    assert len(limiter) <= 100


def test_the_limiter_forgets_old_attempts(clock: Clock) -> None:
    limiter = AttemptLimiter(limit=2, window=timedelta(minutes=1), now=clock)
    limiter.record("a")
    limiter.record("a")
    with pytest.raises(AppError):
        limiter.check("a")

    clock.value += timedelta(minutes=2)

    limiter.check("a")  # no error
