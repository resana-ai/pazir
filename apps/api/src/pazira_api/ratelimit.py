"""Fixed-window rate limits for the sensitive paths of the product doc (§6 "محدودیت نرخ").

Valkey in staging and production (shared by every pod), memory in local runs and tests. A refused
call is ``429 rate-limited`` with ``Retry-After``; the caller decides what else to do (for example
alerting the owner when someone opens too many documents).
"""

import time
from typing import Protocol

from redis.asyncio import Redis

from pazira_api.errors import Problem


class Counter(Protocol):
    async def hit(self, key: str, window_seconds: int) -> int: ...


class MemoryCounter:
    def __init__(self) -> None:
        self._windows: dict[str, tuple[float, int]] = {}

    async def hit(self, key: str, window_seconds: int) -> int:
        now = time.monotonic()
        start, count = self._windows.get(key, (now, 0))
        if now - start >= window_seconds:
            start, count = now, 0
        self._windows[key] = (start, count + 1)
        return count + 1


class RedisCounter:  # pragma: no cover - exercised against Valkey in the compose stack
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, key: str, window_seconds: int) -> int:
        bucket = f"rl:{key}:{int(time.time()) // window_seconds}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(bucket)
            pipe.expire(bucket, window_seconds)
            count, _ = await pipe.execute()
        return int(count)


async def limit(counter: Counter, key: str, *, max_hits: int, window_seconds: int) -> int:
    """Count one hit; raise 429 when the window is full. Returns the hits in the window."""
    hits = await counter.hit(key, window_seconds)
    if hits > max_hits:
        raise Problem(
            429,
            "rate-limited",
            "Too many requests",
            retry_after=window_seconds,
            limit=max_hits,
        )
    return hits
