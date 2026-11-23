"""Accounts, sessions and password hashing.

The service only exists when ``ENABLE_AUTH`` is true. Until then the app behaves exactly as it
did before accounts were added: anyone with a result id can read that result.

Passwords are hashed with PBKDF2-HMAC-SHA256 from the standard library, so the app gains no
password-hashing dependency. Session tokens are opaque random strings; only the SHA-256 of a
token is stored, so a copy of the database does not hand out live sessions.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import AppError
from app.db.models import SessionRow, UserRow
from app.services.throttle import AttemptLimiter

HASH_SCHEME = "pbkdf2_sha256"  # the name of a scheme, not a secret
SALT_BYTES = 16
TOKEN_BYTES = 32
MIN_PASSWORD_CHARS = 8
MAX_USERNAME_CHARS = 64
MIN_USERNAME_CHARS = 3
_USERNAME = re.compile(r"^[A-Za-z0-9._-]+$")

# Guessing limits (see app/services/throttle.py for what they do and do not promise).
MAX_FAILED_LOGINS = 5  # wrong passwords per name before further attempts are refused
LOGIN_WINDOW = timedelta(minutes=15)
MAX_REGISTRATIONS = 20  # new accounts, across everyone, per window
REGISTER_WINDOW = timedelta(minutes=1)


@dataclass(frozen=True)
class UserRecord:
    """An account, without the password hash."""

    id: UUID
    username: str
    created_at: datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"), validate=True)


def hash_password(password: str, iterations: int) -> str:
    """``pbkdf2_sha256$<iterations>$<salt>$<hash>``."""
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{HASH_SCHEME}${iterations}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    """Whether ``password`` produced ``stored``. A malformed hash is a false, never a crash."""
    try:
        scheme, iterations_text, salt_text, digest_text = stored.split("$")
        if scheme != HASH_SCHEME:
            return False
        iterations = int(iterations_text)
        salt = _unb64(salt_text)
        expected = _unb64(digest_text)
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def token_hash(token: str) -> str:
    """The SHA-256 of a session token: what the database holds."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def validate_username(username: str) -> str:
    """The username as it will be stored, or an error.

    Names are lower-cased, so ``Jane`` and ``jane`` are the same account and the endpoint
    cannot be used to work out which names exist.
    """
    name = username.strip().lower()
    if not MIN_USERNAME_CHARS <= len(name) <= MAX_USERNAME_CHARS or not _USERNAME.match(name):
        raise AppError(
            "invalid_request",
            "A username must be 3 to 64 letters, digits, dots, dashes or underscores.",
        )
    return name


def validate_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_CHARS:
        raise AppError(
            "invalid_request",
            f"A password must be at least {MIN_PASSWORD_CHARS} characters.",
        )
    return password


class AuthService:
    """Users and sessions. One instance per app; it owns its own sessions."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        password_iterations: int = 600_000,
        session_ttl_hours: int = 24,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self._session_factory = session_factory
        self._password_iterations = password_iterations
        self._session_ttl_hours = session_ttl_hours
        self._now = now
        self._logins = AttemptLimiter(limit=MAX_FAILED_LOGINS, window=LOGIN_WINDOW, now=now)
        self._registrations = AttemptLimiter(
            limit=MAX_REGISTRATIONS, window=REGISTER_WINDOW, now=now
        )
        # A hash nobody can match, checked when the name is unknown, so that an unknown name costs
        # the same time as a wrong password and the response time does not reveal which exist.
        self._decoy_hash = hash_password(secrets.token_urlsafe(16), password_iterations)

    def register(self, username: str, password: str) -> tuple[UserRecord, str]:
        """Make an account and sign it in."""
        self._registrations.check("register")
        self._registrations.record("register")
        name = validate_username(username)
        validate_password(password)
        now = self._now()
        user = UserRecord(id=uuid4(), username=name, created_at=now)
        with self._session_factory() as db:
            db.add(
                UserRow(
                    id=user.id,
                    username=user.username,
                    password_hash=hash_password(password, self._password_iterations),
                    created_at=now,
                )
            )
            try:
                db.flush()
            except IntegrityError:
                db.rollback()
                raise AppError("conflict", "That username is already taken.") from None
            db.commit()
        return user, self._start_session(user.id)

    def login(self, username: str, password: str) -> tuple[UserRecord, str]:
        """Sign an existing account in, or refuse.

        The same message is given for an unknown username and a wrong password, so the endpoint
        cannot be used to find out which usernames exist.
        """
        name = username.strip().lower()
        self._logins.check(name)  # before any hashing, so a refused attempt costs almost nothing
        with self._session_factory() as db:
            row = db.execute(select(UserRow).where(UserRow.username == name)).scalar_one_or_none()
            stored = row.password_hash if row is not None else self._decoy_hash
            matches = verify_password(password, stored)
            if row is None or not matches:
                self._logins.record(name)
                raise AppError("unauthorized", "That username or password is not right.")
            user = UserRecord(id=row.id, username=row.username, created_at=row.created_at)
        self._logins.clear(name)
        return user, self._start_session(user.id)

    def logout(self, token: str) -> bool:
        """End a session. Returns whether there was one to end."""
        with self._session_factory() as db:
            result = db.execute(
                delete(SessionRow).where(SessionRow.token_hash == token_hash(token))
            )
            db.commit()
            return bool(result.rowcount)  # type: ignore[attr-defined]

    def authenticate(self, token: str) -> UserRecord | None:
        """The user a token belongs to, or None if there is no live session for it."""
        now = self._now()
        with self._session_factory() as db:
            row = db.get(SessionRow, token_hash(token))
            if row is None:
                return None
            if row.expires_at <= now:
                db.delete(row)
                db.commit()
                return None
            user = db.get(UserRow, row.user_id)
            if user is None:
                db.delete(row)
                db.commit()
                return None
            return UserRecord(id=user.id, username=user.username, created_at=user.created_at)

    def delete_sessions_for(self, user_id: UUID) -> int:
        """End every session of one user (used when an account is removed)."""
        with self._session_factory() as db:
            result = db.execute(delete(SessionRow).where(SessionRow.user_id == user_id))
            db.commit()
            return int(result.rowcount or 0)  # type: ignore[attr-defined]

    def _start_session(self, user_id: UUID) -> str:
        """Make a session token and store only its hash."""
        token = secrets.token_urlsafe(TOKEN_BYTES)
        now = self._now()
        with self._session_factory() as db:
            db.add(
                SessionRow(
                    token_hash=token_hash(token),
                    user_id=user_id,
                    created_at=now,
                    expires_at=now + timedelta(hours=self._session_ttl_hours),
                )
            )
            db.commit()
        return token
