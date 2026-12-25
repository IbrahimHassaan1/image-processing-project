"""Security guards (T063) — PRD §11, Constitution V (safe/private ingestion).

Two hardening layers that belong to the HTTP edge rather than any single endpoint:

* **Rate limiting** — a small in-process sliding-window limiter keyed by client IP and
  route bucket, so upload/job bursts are shed with a standard ``429`` + ``Retry-After``
  before they can saturate decode/queue workers. The limiter is pure logic (an injected
  clock makes it testable without sleeping — no timers in CI).
* **Response hardening** — ``nosniff``/``DENY``/``no-store`` headers on every response so
  a private, retention-scoped artefact is never cached by a shared proxy and never
  content-sniffed into an active context (Constitution V).

Redis-backed distributed limiting is intentionally not assumed here (research: Redis is
optional); this satisfies the per-instance guard and leaves a clean seam to swap in a
shared backend without changing the middleware contract.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


@dataclass(frozen=True)
class RateLimits:
    """Requests-per-minute budgets per guarded bucket (PRD §11 abuse controls)."""

    uploads_per_min: int = 30
    jobs_per_min: int = 60


class RateLimiter:
    """Sliding-window counter. ``allow`` returns ``None`` when permitted, else the
    whole seconds to wait (a ready ``Retry-After`` value)."""

    def __init__(
        self,
        *,
        limit: int,
        window_s: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window_s = window_s
        self._clock = clock
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def allow(self, key: str, bucket: str) -> int | None:
        now = self._clock()
        hits = self._hits[(key, bucket)]
        cutoff = now - self.window_s
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if len(hits) >= self.limit:
            return max(1, int(hits[0] + self.window_s - now) + 1)
        hits.append(now)
        return None


#: Buckets mapped to the ``RateLimits`` field that governs them.
_BUCKET_FIELDS = {
    "uploads": "uploads_per_min",
    "jobs": "jobs_per_min",
}

#: Hardening headers applied to every response (Constitution V / PRD §11).
_HARDENING_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "cache-control": "no-store",
}


def _bucket_for(path: str) -> str | None:
    """Classify a request path into a rate-limit bucket, or None if unthrottled."""
    if path.startswith("/v1/uploads"):
        return "uploads"
    if path.startswith("/v1/jobs"):
        return "jobs"
    return None


def install_security(
    app: FastAPI,
    limits: RateLimits,
    *,
    limiter_factory: Callable[[int], RateLimiter] | None = None,
) -> None:
    """Attach hardening-header and rate-limit middleware to ``app``.

    ``limiter_factory`` lets tests inject a fixed clock; production defaults to real
    monotonic time. One limiter per bucket is created lazily from ``limits``.
    """
    factory = limiter_factory or (lambda limit: RateLimiter(limit=limit, window_s=60.0))
    buckets: dict[str, RateLimiter] = {}

    def _limiter(bucket: str) -> RateLimiter:
        if bucket not in buckets:
            limit = getattr(limits, _BUCKET_FIELDS[bucket])
            buckets[bucket] = factory(limit)
        return buckets[bucket]

    @app.middleware("http")
    async def _security_headers(request: Request, call_next):
        response = await call_next(request)
        for header, value in _HARDENING_HEADERS.items():
            response.headers[header] = value
        return response

    @app.middleware("http")
    async def _rate_limit(request: Request, call_next):
        bucket = _bucket_for(request.url.path)
        if bucket is not None and request.method in ("POST", "PUT", "PATCH"):
            client = request.client.host if request.client else "unknown"
            retry_after = _limiter(bucket).allow(client, bucket)
            if retry_after is not None:
                return JSONResponse(
                    status_code=429,
                    content={"detail": {"code": "rate_limited", "message": "Too many requests."}},
                    headers={"retry-after": str(retry_after)},
                )
        return await call_next(request)


def apply_limits(limits: Iterable[tuple[str, int]]) -> RateLimits:  # pragma: no cover - helper
    """Convenience for building ``RateLimits`` from a mapping of bucket -> per-min."""
    values = dict(limits)
    return RateLimits(
        uploads_per_min=values.get("uploads", RateLimits.uploads_per_min),
        jobs_per_min=values.get("jobs", RateLimits.jobs_per_min),
    )
