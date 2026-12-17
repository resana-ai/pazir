"""What this process keeps itself while Valkey is away, so that people can go on working.

Every call asks the shared store first. When it does not answer, the store of this process takes
over, and the shared one is tried again after :data:`PAUSE` seconds. Limits still count then, each
process for itself. An assistant's change through ``/mcp`` never uses this: a key that only one
process knows cannot stop the same change in another one, so such a call is refused.
"""

import time
from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from redis.exceptions import ConnectionError as Away
from redis.exceptions import ReadOnlyError
from redis.exceptions import TimeoutError as Slow

AWAY = (Away, Slow, ReadOnlyError, OSError)
PAUSE = 5.0

log = structlog.get_logger()


class Spare:
    def __init__(self, shared: Any, own: Any) -> None:
        self.shared = shared
        self._own = own
        self._again = 0.0

    async def ask(self, call: Callable[[Any], Awaitable[Any]]) -> Any:
        if time.monotonic() >= self._again:
            try:
                return await call(self.shared)
            except AWAY as exc:
                self._again = time.monotonic() + PAUSE
                log.warning("valkey.away", error=type(exc).__name__)
        return await call(self._own)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)

        async def asked(*args: Any, **options: Any) -> Any:
            return await self.ask(lambda store: getattr(store, name)(*args, **options))

        return asked
