"""Tiny in-memory sliding-window rate limiter for auth endpoints (single-process deployments)."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class RateLimiter:
    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)
        self.enabled = True

    def check(self, request: Request, bucket: str, limit: int, window_s: int) -> None:
        if not self.enabled:
            return
        ip = request.client.host if request.client else "unknown"
        key, now = f"{bucket}:{ip}", time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > window_s:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Please wait and try again.")
        q.append(now)


limiter = RateLimiter()
