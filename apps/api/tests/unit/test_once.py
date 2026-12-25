"""A tool call acts once per key, and a slow one answers before its caller gives up."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent

from pazira_api.mcp.once import MemoryKeep, Once, RedisKeep

pytestmark = pytest.mark.anyio
Run = Callable[[], Awaitable[Any]]


class Record:
    """Counts how often the tool really acted."""

    def __init__(self, says: dict[str, Any] | None = None, takes: float = 0) -> None:
        self.times, self.takes, self.says = 0, takes, says or {"status": "done"}

    async def __call__(self) -> Any:
        await asyncio.sleep(self.takes)
        self.times += 1
        said = {**self.says, "number": self.times}
        return CallToolResult(
            content=[TextContent(type="text", text="ok")], structured_content=said
        )


async def ask(once: Once, keep: Any, run: Run, key: str | None = "k1", **over: Any) -> Any:
    given = {"who": "org|sara", "tool": "send_offer", "arguments": {"offer": "o1"}, **over}
    return (await once(keep, run, key=key, **given)).structured_content


async def test_the_same_key_acts_once_and_gives_the_same_answer() -> None:
    once, keep, act = Once(), MemoryKeep(), Record()
    first = await ask(once, keep, act)
    assert await ask(once, keep, act) == first
    assert act.times == 1
    # another key, another person or another tool is another call
    await ask(once, keep, act, key="k2")
    await ask(once, keep, act, who="org|kaveh")
    await ask(once, keep, act, tool="withdraw_offer")
    assert act.times == 4


async def test_two_at_the_same_time_act_once() -> None:
    once, keep, act = Once(), MemoryKeep(), Record(takes=0.05)
    first, second = await asyncio.gather(ask(once, keep, act), ask(once, keep, act))
    assert first == second
    assert act.times == 1


async def test_a_key_is_for_one_set_of_arguments() -> None:
    once, keep, act = Once(), MemoryKeep(), Record()
    await ask(once, keep, act)
    with pytest.raises(ToolError, match="idempotency-key-reused"):
        await ask(once, keep, act, arguments={"offer": "o2"})
    assert act.times == 1


@pytest.mark.parametrize("says", [{"error": "forbidden"}, {"status": "pending_approval"}])
async def test_a_call_that_did_nothing_runs_again(says: dict[str, Any]) -> None:
    once, keep, act = Once(asks_again=frozenset({"pending_approval"})), MemoryKeep(), Record(says)
    await ask(once, keep, act)
    await ask(once, keep, act)
    assert act.times == 2


async def test_a_refusal_frees_the_key() -> None:
    once, keep, act = Once(), MemoryKeep(), Record()

    async def refused() -> Any:
        raise ToolError("forbidden: not now")

    with pytest.raises(ToolError, match="forbidden"):
        await ask(once, keep, refused)
    assert (await ask(once, keep, act))["status"] == "done"


@pytest.mark.parametrize("keys", [("k1", "k1"), ("k1", "k2"), (None, None)])
async def test_a_slow_call_answers_working_and_then_its_result(keys: tuple[Any, Any]) -> None:
    once, keep, act = Once(patience=0.05), MemoryKeep(), Record(takes=0.15)
    first = await ask(once, keep, act, key=keys[0])
    assert first["status"] == "working"
    assert "same arguments" in first["message"]
    again = await ask(once, keep, act, key=keys[1])
    assert again["status"] == "working"
    await asyncio.sleep(0.2)
    assert await ask(once, keep, act, key=keys[1]) == {"status": "done", "number": 1}
    assert act.times == 1
    # the result was handed over: with a new key the same words are a new request
    await ask(once, keep, act, key="k9")
    await asyncio.sleep(0.2)
    assert act.times == 2


async def test_a_second_key_for_a_slow_call_also_keeps_its_receipt() -> None:
    once, keep, act = Once(patience=0.01), MemoryKeep(), Record(takes=0.08)
    assert (await ask(once, keep, act))["status"] == "working"
    assert (await ask(once, keep, act, key="retry"))["status"] == "working"
    await asyncio.sleep(0.1)
    answer = await ask(once, keep, act)
    assert answer == {"status": "done", "number": 1}
    assert await ask(once, keep, act, key="retry") == answer
    assert await ask(once, keep, act, key="retry") == answer
    assert act.times == 1


async def test_a_slow_call_cannot_override_a_key_bound_to_other_arguments() -> None:
    once, keep, act = Once(patience=0.01), MemoryKeep(), Record()
    first = await ask(once, keep, act, key="old", arguments={"offer": "o2"})
    act.takes = 0.05
    assert (await ask(once, keep, act))["status"] == "working"
    with pytest.raises(ToolError, match="idempotency-key-reused"):
        await ask(once, keep, act, key="old")
    await asyncio.sleep(0.08)
    assert await ask(once, keep, act, key="old", arguments={"offer": "o2"}) == first
    assert (await ask(once, keep, act))["number"] == act.times == 2


async def test_a_slow_call_after_a_yes_says_started() -> None:
    once, keep = Once(patience=0.01), MemoryKeep()
    said = await ask(once, keep, Record(takes=0.05), approved=True)
    assert said["status"] == "started"
    assert "Do not call" in said["message"]


async def test_a_slow_call_that_fails_says_so_when_asked_again() -> None:
    once, keep = Once(patience=0.01), MemoryKeep()

    async def fails() -> Any:
        await asyncio.sleep(0.03)
        raise ToolError("conflict: already sent")

    await ask(once, keep, fails)
    await asyncio.sleep(0.05)
    told = await once(
        keep, fails, who="org|sara", tool="send_offer", arguments={"offer": "o1"}, key="k1"
    )
    assert told.is_error
    assert "already sent" in told.content[0].text


async def test_a_client_that_leaves_does_not_stop_the_call() -> None:
    once, keep, act = Once(), MemoryKeep(), Record(takes=0.05)
    caller = asyncio.create_task(ask(once, keep, act))
    await asyncio.sleep(0.01)
    caller.cancel()
    await asyncio.sleep(0.1)
    assert (await ask(once, keep, act))["number"] == 1
    assert act.times == 1


async def test_without_a_memory_reads_run_and_changes_do_not() -> None:
    class Away:
        async def get(self, name: str) -> Any:
            raise ConnectionError(name)

    once, act = Once(), Record()
    with pytest.raises(ToolError, match="nothing was done"):
        await ask(once, RedisKeep(Away()), act)
    assert act.times == 0
    assert (await ask(once, RedisKeep(Away()), act, key=None))["number"] == 1
