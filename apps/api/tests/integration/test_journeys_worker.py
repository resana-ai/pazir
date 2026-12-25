"""The journeys worker process: timer and housekeeping loops, health and metrics endpoints."""

from typing import Any

import anyio
import pytest

from pazira_journeys import worker

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_worker_loops_and_health(scenario: Any) -> None:
    await scenario.signed_hire()
    runtime = scenario.runtime(days_ahead=40)
    assert await worker.due_count(runtime) > 0
    assert await worker.timers_once(runtime) > 0
    assert await worker.due_count(runtime) == 0
    assert await worker.housekeeping_once(runtime) == {"rendered": 0, "batches": 0, "exports": 0}
    assert (await worker.health(runtime, "/livez"))[0] == 200
    assert (await worker.health(runtime, "/readyz"))[0] == 200
    status, body, _ = await worker.health(runtime, "/metrics")
    assert status == 200
    assert b"pazira_journey_timers_total" in body
    assert (await worker.health(runtime, "/nope"))[0] == 404


async def test_worker_serves_http_and_stops(scenario: Any) -> None:
    runtime = scenario.runtime()
    stop = anyio.Event()
    async with anyio.create_task_group() as tg:
        tg.start_soon(worker._serve_health, runtime, 18765, stop)
        await anyio.sleep(0.2)
        stream = await anyio.connect_tcp("127.0.0.1", 18765)
        async with stream:
            await stream.send(b"GET /livez HTTP/1.1\r\nHost: x\r\n\r\n")
            reply = await stream.receive()
        assert reply.startswith(b"HTTP/1.1 200 OK")
        calls = 0

        async def work() -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("one bad iteration")
            if calls == 3:
                stop.set()

        await worker._loop("probe", 0.01, work, stop)
        assert calls == 3
        tg.cancel_scope.cancel()
