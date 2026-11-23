"""A small in-memory limiter for guessable endpoints (sign-in and registration).

It counts attempts per key inside a sliding window. The state lives in this process only: it is
reset by a restart, and with several workers each keeps its own count, so the effective limit is
the limit times the number of workers. That is enough to turn password guessing from thousands of
tries a minute into a handful, which is the purpose here; a shared limiter (a database table or
a reverse proxy) is the upgrade if the app is ever exposed to strangers.
"""

from __future__ import annotations

import threading
from collections import OrderedDict, deque
from collections.abc import Callable
from datetime import datetime, timedelta

from app.core.errors import AppError


class AttemptLimiter:
    """``check`` refuses a key that already has ``limit`` attempts in the last ``window``.

    Memory is bounded: past ``max_keys`` distinct keys the least recently used are forgotten, so
    a flood of made-up names cannot grow the table without limit.
    """

    def __init__(
        self,
        *,
        limit: int,
        window: timedelta,
        now: Callable[[], datetime],
        max_keys: int = 10_000,
    ) -> None:
        self._limit = limit
        self._window = window
        self._now = now
        self._max_keys = max_keys
        self._attempts: OrderedDict[str, deque[datetime]] = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._attempts)

    def _recent(self, key: str, now: datetime) -> deque[datetime] | None:
        attempts = self._attempts.get(key)
        if attempts is None:
            return None
        cutoff = now - self._window
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        if not attempts:
            del self._attempts[key]
            return None
        return attempts

    def check(self, key: str) -> None:
        """Raise ``too_many_attempts`` if ``key`` is over the limit. Counts nothing itself."""
        with self._lock:
            attempts = self._recent(key, self._now())
            if attempts is not None and len(attempts) >= self._limit:
                raise AppError("too_many_attempts")

    def record(self, key: str) -> None:
        """Count one attempt for ``key``."""
        with self._lock:
            now = self._now()
            attempts = self._recent(key, now)
            if attempts is None:
                attempts = self._attempts[key] = deque()
            attempts.append(now)
            self._attempts.move_to_end(key)
            while len(self._attempts) > self._max_keys:
                self._attempts.popitem(last=False)

    def clear(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)
