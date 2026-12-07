"""A small in-process sliding-window rate limiter.

Enough for a single API instance in dev and for protecting the public token
endpoint. A multi-instance deployment should back this with a shared store
(Redis); the interface stays the same.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    allowed: bool
    retry_after_s: int


class SlidingWindowRateLimiter:
    def __init__(self, *, limit: int, window_s: float) -> None:
        self._limit = limit
        self._window = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, *, now: float | None = None) -> RateLimitResult:
        now = now if now is not None else time.monotonic()
        window_start = now - self._window
        hits = self._hits[key]
        while hits and hits[0] < window_start:
            hits.popleft()
        if len(hits) >= self._limit:
            retry_after = max(1, int(self._window - (now - hits[0])))
            return RateLimitResult(allowed=False, retry_after_s=retry_after)
        hits.append(now)
        return RateLimitResult(allowed=True, retry_after_s=0)
