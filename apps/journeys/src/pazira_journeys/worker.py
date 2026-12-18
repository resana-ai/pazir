"""The journeys worker (``python -m pazira_journeys``).

Four loops in one process, each safe to run in several replicas (``SKIP LOCKED`` everywhere):

- timers: due journey timers → activities (reminders, escalations, check-ins, probation alerts);
- housekeeping: PDFs still to render, confirmed bulk sends and queued exports;
- relay: the outbox to Kafka (when ``PAZIRA_KAFKA_BOOTSTRAP`` is set);
- consumer: Core and partner events (when ``PAZIRA_KAFKA_BOOTSTRAP`` is set).

A small HTTP endpoint answers ``/livez``, ``/readyz`` and ``/metrics`` for Kubernetes and
Prometheus. KEDA scales the deployment on the number of due timers.
"""

import signal
from collections.abc import Awaitable, Callable
from typing import Any

import anyio
import structlog
from prometheus_client import Counter, Gauge, generate_latest
from sqlalchemy import func, select, text

from pazira_api.db import system_session
from pazira_api.models import JourneyTimer
from pazira_api.runtime import Runtime, build_runtime
from pazira_api.services import journeys
from pazira_api.settings import get_settings
from pazira_common.logs import configure_logging

log = structlog.get_logger()

TIMERS = Counter("pazira_journey_timers_total", "Journey timers handled by this worker")
HOUSEKEEPING = Counter("pazira_journey_housekeeping_total", "Queued items handled", ["kind"])
DUE = Gauge("pazira_journey_timers_due", "Timers due now and not yet fired")
FAILURES = Counter("pazira_journey_loop_failures_total", "Loop iterations that failed", ["loop"])
HOUSEKEEPING_SECONDS = 10.0


async def timers_once(runtime: Runtime) -> int:
    handled = 0
    while batch := await journeys.run_due(runtime):
        handled += batch
        TIMERS.inc(batch)
    return handled


async def due_count(runtime: Runtime) -> int:
    async with system_session(runtime.sessionmaker) as session:
        count = await session.scalar(
            select(func.count())
            .select_from(JourneyTimer)
            .where(JourneyTimer.status == "scheduled", JourneyTimer.due_at <= runtime.clock())
        )
    return int(count or 0)


async def housekeeping_once(runtime: Runtime) -> dict[str, int]:
    counts = await journeys.run_housekeeping(runtime)
    for kind, value in counts.items():
        HOUSEKEEPING.labels(kind).inc(value)
    return counts


async def _loop(
    name: str, every: float, work: Callable[[], Awaitable[Any]], stop: anyio.Event
) -> None:
    while not stop.is_set():
        try:
            await work()
        except Exception:
            FAILURES.labels(name).inc()
            log.exception("loop_failed", loop=name)
        with anyio.move_on_after(every):
            await stop.wait()


async def _relay(runtime: Runtime, stop: anyio.Event) -> None:  # pragma: no cover - Kafka
    from aiokafka import AIOKafkaProducer

    from pazira_api.events.relay import relay_once

    producer = AIOKafkaProducer(
        bootstrap_servers=runtime.settings.kafka_bootstrap, enable_idempotence=True, acks="all"
    )
    await producer.start()
    try:
        while not stop.is_set():
            if await relay_once(runtime.sessionmaker, producer, runtime.platform) == 0:
                with anyio.move_on_after(0.5):
                    await stop.wait()
    finally:
        await producer.stop()


async def _consume(runtime: Runtime, stop: anyio.Event) -> None:  # pragma: no cover - Kafka
    from aiokafka import AIOKafkaConsumer

    from pazira_api.events.consumer import AGAIN_SECONDS, CONSUMER, again, process
    from pazira_api.events.handlers import HANDLERS, TOPICS

    consumer = AIOKafkaConsumer(
        *TOPICS,
        bootstrap_servers=runtime.settings.kafka_bootstrap,
        group_id=CONSUMER,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    await consumer.start()
    due = 0.0
    try:
        while not stop.is_set():
            if anyio.current_time() >= due:
                due = anyio.current_time() + AGAIN_SECONDS
                try:
                    await again(runtime, HANDLERS)
                except Exception:
                    log.exception("set_aside_not_tried")
            batch = await consumer.getmany(timeout_ms=500, max_records=100)
            records = [record for found in batch.values() for record in found]
            for record in records:
                if not await process(runtime, HANDLERS, record, stop=stop):
                    break
            else:
                if records:
                    await consumer.commit()
    finally:
        await consumer.stop()


async def health(runtime: Runtime, path: str) -> tuple[int, bytes, str]:
    if path == "/livez":
        return 200, b'{"status":"ok"}', "application/json"
    if path == "/readyz":
        try:
            async with system_session(runtime.sessionmaker) as session:
                await session.execute(text("SELECT 1"))
        except Exception:
            return 503, b'{"status":"unavailable"}', "application/json"
        return 200, b'{"status":"ok"}', "application/json"
    if path == "/metrics":
        DUE.set(await due_count(runtime))
        return 200, generate_latest(), "text/plain; version=0.0.4"
    return 404, b'{"status":"not found"}', "application/json"


async def _serve_health(runtime: Runtime, port: int, stop: anyio.Event) -> None:
    async def respond(stream: anyio.abc.SocketStream) -> None:
        async with stream:
            request = await stream.receive(4096)
            parts = request.split(b" ", 2)
            path = parts[1].decode("latin-1") if len(parts) > 1 else "/"
            status, body, content_type = await health(runtime, path)
            reason = {200: "OK", 404: "Not Found", 503: "Service Unavailable"}[status]
            head = (
                f"HTTP/1.1 {status} {reason}\r\nContent-Type: {content_type}\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
            )
            await stream.send(head.encode() + body)

    listener = await anyio.create_tcp_listener(local_port=port)
    async with listener, anyio.create_task_group() as tg:
        tg.start_soon(listener.serve, respond)
        await stop.wait()
        tg.cancel_scope.cancel()


async def run(runtime: Runtime, *, port: int = 8000) -> None:
    stop = anyio.Event()
    settings = runtime.settings

    async with anyio.create_task_group() as tg:

        async def watch_signals() -> None:  # pragma: no cover - process signals
            with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
                async for _ in signals:
                    stop.set()
                    return

        tg.start_soon(watch_signals)
        tg.start_soon(_serve_health, runtime, port, stop)
        tg.start_soon(
            _loop, "timers", settings.journeys_poll_seconds, lambda: timers_once(runtime), stop
        )
        tg.start_soon(
            _loop, "housekeeping", HOUSEKEEPING_SECONDS, lambda: housekeeping_once(runtime), stop
        )
        if settings.kafka_bootstrap:  # pragma: no cover - Kafka
            tg.start_soon(_relay, runtime, stop)
            tg.start_soon(_consume, runtime, stop)
        else:
            log.warning("kafka_disabled", reason="PAZIRA_KAFKA_BOOTSTRAP is not set")
        await stop.wait()
        tg.cancel_scope.cancel()


def main() -> None:  # pragma: no cover - process entrypoint
    settings = get_settings()
    configure_logging(settings.log_level)
    runtime = build_runtime(settings)
    log.info("journeys_started", poll_seconds=settings.journeys_poll_seconds)
    anyio.run(run, runtime)
