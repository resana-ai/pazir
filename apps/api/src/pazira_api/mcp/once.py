"""A tool call that changes something acts once, and no caller waits longer than Core does.

Resana sends every call that changes something with an ``Idempotency-Key`` and never repeats it by
itself. When the answer got lost, the assistant may ask for the same call again: the key is then
the same, and the first answer is given instead of acting twice.

- The key belongs to one verified person, company and tool; the arguments must be the same.
- A call runs in its own task: a client that stops waiting does not stop it halfway.
- A second call while the first still runs waits for the first one's answer.
- After ``patience`` seconds the answer is ``working``. The call goes on, and the same call asked
  again (same person, tool and arguments, any key) gets its result, once.
- A call that needed a person's yes answers ``started`` instead: asked again, it would need a
  second yes. A read tool shows how it went.
- A failed call did nothing, so its key is free again. ``asks_again`` names answers that are not
  the end of a call either: Resana sends the call again after the person's yes.
"""

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import uuid4

import structlog
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent

log = structlog.get_logger()

HEADER = "idempotency-key"
KEPT = 24 * 3600  # an answer, in seconds
LEASE = 600  # a call without an answer yet: its program may have stopped
PATIENCE = 20.0  # Core ends a call after 30 seconds
WORKING = "Not finished yet. Call this tool again with exactly the same arguments."
STARTED = (
    "Started, and still being done. Do not call this tool again: a read tool shows the result."
)
REUSED = "idempotency-key-reused: this Idempotency-Key was used for other arguments"
DOWN = "upstream-unavailable: nothing was done; try again in a moment"


class Keep(Protocol):
    """Short-lived texts by name; ``add`` is true for the first caller only."""

    async def add(self, name: str, text: str, seconds: int) -> bool: ...
    async def put(self, name: str, text: str, seconds: int) -> None: ...
    async def get(self, name: str) -> str | None: ...
    async def drop(self, name: str) -> None: ...


class MemoryKeep:
    """For one process: local runs and tests."""

    def __init__(self) -> None:
        self._texts: dict[str, tuple[float, str]] = {}

    async def add(self, name: str, text: str, seconds: int) -> bool:
        if await self.get(name) is not None:
            return False
        await self.put(name, text, seconds)
        return True

    async def put(self, name: str, text: str, seconds: int) -> None:
        now = time.monotonic()
        self._texts = {n: kept for n, kept in self._texts.items() if kept[0] > now}
        self._texts[name] = (now + seconds, text)

    async def get(self, name: str) -> str | None:
        kept = self._texts.get(name)
        return kept[1] if kept and kept[0] > time.monotonic() else None

    async def drop(self, name: str) -> None:
        self._texts.pop(name, None)


class RedisKeep:
    def __init__(self, redis: Any) -> None:
        self._redis = redis

    async def add(self, name: str, text: str, seconds: int) -> bool:
        return bool(await self._redis.set(f"mcp:{name}", text, nx=True, ex=seconds))

    async def put(self, name: str, text: str, seconds: int) -> None:
        await self._redis.set(f"mcp:{name}", text, ex=seconds)

    async def get(self, name: str) -> str | None:
        text = await self._redis.get(f"mcp:{name}")
        return text.decode() if isinstance(text, bytes) else text

    async def drop(self, name: str) -> None:
        await self._redis.delete(f"mcp:{name}")


def digest(*parts: Any) -> str:
    text = json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class _Running:
    name: str
    same: str
    keyed: bool
    late: bool = False


@dataclass
class Once:
    patience: float = PATIENCE
    asks_again: frozenset[str] = frozenset()
    _tasks: set[asyncio.Task[Any]] = field(default_factory=set)

    async def __call__(
        self,
        keep: Keep,
        run: Callable[[], Awaitable[Any]],
        *,
        who: str,
        tool: str,
        arguments: dict[str, Any],
        key: str | None = None,
        output: dict[str, Any] | None = None,
        approved: bool = False,
    ) -> Any:
        """``key`` only for a tool that changes something; ``output``: the tool's schema;
        ``approved``: a person's yes is needed for this tool."""

        def later(since: float) -> CallToolResult:
            return _later(output, approved, since)

        same = digest(who, tool, arguments)
        try:
            late = await keep.get(f"late:{same}")
        except Exception as exc:  # without a memory a change could happen twice; a read may run
            log.warning("mcp.memory_unavailable", tool=tool, error=type(exc).__name__)
            if key:
                raise ToolError(DOWN) from exc
            return await run()
        name = digest(who, tool, "key", key) if key else uuid4().hex
        if late is not None and key and name != late:
            # A retry may use another key while the first call is still running. Bind
            # that key before waiting, even if the caller times out or disconnects.
            alias = json.dumps({"same": same, "original": late})
            if not await keep.add(f"call:{name}", alias, KEPT):
                bound = await keep.get(f"call:{name}")
                if bound and json.loads(bound).get("original") != late:
                    late = None  # this key already belongs to a different call
        if late is not None:
            since, answer = await self._join(keep, name if key else late, same)
            if since is not None:
                return later(since)
            await keep.drop(f"late:{same}")
            if answer is not None:
                return answer
        now = time.time()
        claim = json.dumps({"same": same, "at": now})
        if key:
            while not await keep.add(f"call:{name}", claim, LEASE):
                since, answer = await self._join(keep, name, same)
                if since is not None:
                    return later(since)
                if answer is not None:
                    return answer
        call = _Running(name, same, keyed=key is not None)
        task = asyncio.create_task(self._run(keep, call, run))
        self._tasks.add(task)
        task.add_done_callback(self._ended)
        await asyncio.wait({task}, timeout=self.patience)
        if not task.done():
            call.late = True
            if not key:  # unless it ended just now
                await keep.add(f"call:{name}", claim, LEASE)
            await keep.put(f"late:{same}", name, LEASE)
            return later(now)
        return task.result()

    def _ended(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled():
            task.exception()  # a late call's error is in its answer

    async def _run(self, keep: Keep, call: _Running, run: Callable[[], Awaitable[Any]]) -> Any:
        name = f"call:{call.name}"
        try:
            result = await run()
        except Exception as exc:
            if call.late:
                said = CallToolResult(
                    content=[TextContent(type="text", text=str(exc))], is_error=True
                )
                await self._tell(keep, call, said, LEASE)
            elif call.keyed:
                await keep.drop(name)
            raise
        ended = self._ended_well(result)
        if call.late or (call.keyed and ended):
            await self._tell(keep, call, result, KEPT if ended else LEASE)
        elif call.keyed:
            await keep.drop(name)
        return result

    async def _tell(self, keep: Keep, call: _Running, result: Any, seconds: int) -> None:
        kept = result.model_dump(mode="json", by_alias=True, exclude_none=True)
        text = json.dumps({"same": call.same, "result": kept}, ensure_ascii=False)
        try:
            await keep.put(f"call:{call.name}", text, seconds)
        except Exception as exc:  # it is done all the same; the claim stays for a while
            log.warning("mcp.answer_not_kept", error=type(exc).__name__)

    def _ended_well(self, result: Any) -> bool:
        if not isinstance(result, CallToolResult) or result.is_error:
            return False
        said = result.structured_content or {}
        return not said.get("error") and said.get("status") not in self.asks_again

    async def _join(self, keep: Keep, name: str, same: str) -> tuple[float | None, Any]:
        """The answer of a call that ran, or since when it still runs."""
        until = time.monotonic() + self.patience
        while True:
            text = await keep.get(f"call:{name}")
            if text is None:
                return None, None
            kept = json.loads(text)
            if kept["same"] != same:
                raise ToolError(REUSED)
            if "original" in kept:
                source = await keep.get(f"call:{kept['original']}")
                if source is None:
                    await keep.drop(f"call:{name}")
                    return None, None
                kept = json.loads(source)
                if kept["same"] != same or "original" in kept:
                    raise ToolError(REUSED)
            if "result" in kept:
                answer = CallToolResult.model_validate(kept["result"])
                if not self._ended_well(answer):
                    await keep.drop(f"call:{name}")
                return None, answer
            if time.monotonic() >= until:
                return float(kept["at"]), None
            await asyncio.sleep(min(0.2, max(until - time.monotonic(), 0.01)))


def _later(output: dict[str, Any] | None, approved: bool, since: float) -> CallToolResult:
    """``seconds`` changes each time: Core ends a run whose answers bring nothing new."""
    said = {
        "status": "started" if approved else "working",
        "message": STARTED if approved else WORKING,
        "seconds": round(time.time() - since),
    }
    if output is not None and output.get("properties"):  # a client refuses another shape
        text = f"{said['status']}: {said['message']} ({said['seconds']} seconds so far)"
        return CallToolResult(content=[TextContent(type="text", text=text)], is_error=True)
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(said))], structured_content=said
    )
