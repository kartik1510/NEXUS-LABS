"""Accounts and sessions: hashing, registration, sign-in and expiry."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import AppError
from app.db.models import SessionRow, UserRow
from app.db.session import create_all_for_tests, make_engine, make_session_factory
from app.services.auth_service import (
    AuthService,
    hash_password,
    token_hash,
    verify_password,
)

ITERATIONS = 1_000  # the real default is far higher; the tests only need it to be quick


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    engine = make_engine("sqlite://")
    create_all_for_tests(engine)
    return make_session_factory(engine)


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 11, 23, 12, 0, tzinfo=UTC)


@pytest.fixture
def auth(session_factory: sessionmaker[Session], now: datetime) -> AuthService:
    return AuthService(
        session_factory,
        password_iterations=ITERATIONS,
        session_ttl_hours=24,
        now=lambda: now,
    )


def test_a_password_is_never_stored_in_the_clear() -> None:
    stored = hash_password("correct horse battery", ITERATIONS)

    assert "correct horse battery" not in stored
    assert stored.startswith("pbkdf2_sha256$")


def test_the_hash_verifies_the_right_password() -> None:
    stored = hash_password("correct horse battery", ITERATIONS)

    assert verify_password("correct horse battery", stored) is True


def test_the_hash_rejects_a_wrong_password() -> None:
    stored = hash_password("correct horse battery", ITERATIONS)

    assert verify_password("Correct horse battery", stored) is False
    assert verify_password("", stored) is False


def test_two_hashes_of_the_same_password_differ() -> None:
    # A random salt per password, so two users with the same password are not equal.
    first = hash_password("correct horse battery", ITERATIONS)
    second = hash_password("correct horse battery", ITERATIONS)

    assert first != second
    assert verify_password("correct horse battery", first)
    assert verify_password("correct horse battery", second)


@pytest.mark.parametrize("stored", ["", "not-a-hash", "pbkdf2_sha256$x$y", "a$b$c$d"])
def test_a_malformed_hash_is_rejected_instead_of_crashing(stored: str) -> None:
    assert verify_password("anything", stored) is False


def test_a_token_is_stored_only_as_its_hash() -> None:
    token = "a-secret-session-token"

    assert token not in token_hash(token)
    assert len(token_hash(token)) == 64


def test_registering_makes_a_user_and_a_session(auth: AuthService) -> None:
    user, token = auth.register("jane", "correct horse battery")

    assert user.username == "jane"
    assert token
    with auth._session_factory() as db:  # noqa: SLF001 - the test checks the stored row
        row = db.query(UserRow).one()
        assert row.password_hash != "correct horse battery"
        assert row.id == user.id


def test_the_session_is_stored_as_a_hash(auth: AuthService) -> None:
    _user, token = auth.register("jane", "correct horse battery")

    with auth._session_factory() as db:  # noqa: SLF001
        row = db.query(SessionRow).one()
        assert row.token_hash == token_hash(token)
        assert token not in row.token_hash


def test_a_token_authenticates_its_user(auth: AuthService) -> None:
    user, token = auth.register("jane", "correct horse battery")

    assert auth.authenticate(token) is not None
    assert auth.authenticate(token).id == user.id  # type: ignore[union-attr]


def test_an_unknown_token_authenticates_nobody(auth: AuthService) -> None:
    auth.register("jane", "correct horse battery")

    assert auth.authenticate("not-a-real-token") is None


def test_a_session_expires(auth: AuthService, now: datetime) -> None:
    _user, token = auth.register("jane", "correct horse battery")

    auth._now = lambda: now + timedelta(hours=25)  # noqa: SLF001

    assert auth.authenticate(token) is None


def test_logging_out_invalidates_the_token(auth: AuthService) -> None:
    _user, token = auth.register("jane", "correct horse battery")

    assert auth.logout(token) is True
    assert auth.authenticate(token) is None


def test_logging_out_an_unknown_token_is_not_an_error(auth: AuthService) -> None:
    assert auth.logout("not-a-real-token") is False


def test_signing_in_with_the_right_password_works(auth: AuthService) -> None:
    auth.register("jane", "correct horse battery")

    user, token = auth.login("jane", "correct horse battery")

    assert user.username == "jane"
    assert auth.authenticate(token) is not None


def test_signing_in_with_a_wrong_password_is_refused(auth: AuthService) -> None:
    auth.register("jane", "correct horse battery")

    with pytest.raises(AppError) as failure:
        auth.login("jane", "wrong password")

    assert failure.value.code == "unauthorized"


def test_signing_in_as_an_unknown_user_is_refused(auth: AuthService) -> None:
    with pytest.raises(AppError) as failure:
        auth.login("nobody", "correct horse battery")

    assert failure.value.code == "unauthorized"


def test_registering_the_same_username_twice_is_a_conflict(auth: AuthService) -> None:
    auth.register("jane", "correct horse battery")

    with pytest.raises(AppError) as failure:
        auth.register("jane", "another password")

    assert failure.value.code == "conflict"


def test_usernames_are_case_insensitive(auth: AuthService) -> None:
    auth.register("jane", "correct horse battery")

    with pytest.raises(AppError) as failure:
        auth.register("JANE", "another password")

    assert failure.value.code == "conflict"


@pytest.mark.parametrize("username", ["", "ab", "a" * 65, "jane doe", "jane@example.com"])
def test_a_bad_username_is_an_invalid_request(auth: AuthService, username: str) -> None:
    with pytest.raises(AppError) as failure:
        auth.register(username, "correct horse battery")

    assert failure.value.code == "invalid_request"


@pytest.mark.parametrize("password", ["", "short", "1234567"])
def test_a_short_password_is_an_invalid_request(auth: AuthService, password: str) -> None:
    with pytest.raises(AppError) as failure:
        auth.register("jane", password)

    assert failure.value.code == "invalid_request"


def test_a_deleted_user_takes_their_sessions_with_them(
    auth: AuthService, session_factory: sessionmaker[Session]
) -> None:
    _user, token = auth.register("jane", "correct horse battery")

    with session_factory() as db:
        db.delete(db.query(UserRow).one())
        db.commit()

    assert auth.authenticate(token) is None
