"""Simple in-memory sliding-window rate limiter (per process)."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from .errors import RateLimitError

_events: dict[str, deque[float]] = defaultdict(deque)
_lock = Lock()


def check_rate_limit(bucket: str, key: str, limit_per_minute: int) -> None:
    ident = f"{bucket}:{key}"
    now = time.monotonic()
    with _lock:
        q = _events[ident]
        while q and now - q[0] > 60.0:
            q.popleft()
        if len(q) >= limit_per_minute:
            raise RateLimitError(f"Rate limit exceeded ({limit_per_minute}/min). Please retry shortly.")
        q.append(now)
