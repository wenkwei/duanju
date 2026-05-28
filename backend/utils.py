"""Shared utilities: rate limiter, etc."""
import time
from collections import defaultdict
from fastapi import HTTPException


class RateLimiter:
    """Sliding-window in-memory rate limiter."""

    def __init__(self):
        self._windows: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str, max_requests: int, window_sec: int = 60):
        now = time.time()
        window = self._windows[key]
        cutoff = now - window_sec
        while window and window[0] < cutoff:
            window.pop(0)
        if len(window) >= max_requests:
            raise HTTPException(status_code=429, detail="请求过于频繁，请稍后再试")
        window.append(now)


rate_limiter = RateLimiter()
