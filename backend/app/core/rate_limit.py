"""In-memory fixed-window rate limiter for sensitive endpoints.

A reverse proxy should provide real rate limiting in production; this module is
a lightweight, dependency-free guard that is reset on process restart. State is
keyed by client IP and stored in a bounded set of deques so it cannot grow
unboundedly.

The limiter can be switched off entirely via ``RATE_LIMIT_ENABLED=False`` (for
local development and tests) without changing endpoint behaviour.
"""

import threading
import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import HTTPException, Request, status

from backend.app.core.config import get_settings

_lock = threading.Lock()
_state: dict[str, deque[float]] = defaultdict(deque)
MAX_TRACKED_KEYS = 10_000


class InMemoryRateLimiter:
    def __init__(self, attempts: int, window_seconds: int):
        self.attempts = max(1, int(attempts))
        self.window_seconds = max(1, int(window_seconds))

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with _lock:
            if key not in _state and len(_state) >= MAX_TRACKED_KEYS:
                expired = [
                    k for k, q in _state.items()
                    if not q or now - q[-1] >= self.window_seconds
                ]
                for k in expired:
                    del _state[k]
                if len(_state) >= MAX_TRACKED_KEYS:
                    oldest_key = next(iter(_state))
                    del _state[oldest_key]
            dq = _state[key]
            while dq and now - dq[0] >= self.window_seconds:
                dq.popleft()
            if len(dq) >= self.attempts:
                return False
            dq.append(now)
            return True


def reset_rate_limit_state() -> None:
    """Clear limiter state. Used by tests and when reconfiguring."""
    with _lock:
        _state.clear()


def rate_limit(attempts: int, window_seconds: int) -> Callable[[Request], None]:
    """Return a FastAPI dependency enforcing a fixed window per client IP."""

    def dependency(request: Request) -> None:
        settings = get_settings()
        if not getattr(settings, "RATE_LIMIT_ENABLED", True):
            return
        key = request.client.host if request.client else "unknown"
        limiter = InMemoryRateLimiter(attempts, window_seconds)
        if not limiter.allow(key):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again later.",
                headers={"Retry-After": str(limiter.window_seconds)},
            )

    return dependency
