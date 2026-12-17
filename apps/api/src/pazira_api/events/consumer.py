"""Idempotent consumption of Core and partner events (``python -m pazira_api.events.consumer``).

Each CloudEvent id is recorded in ``processed_events`` in the same transaction as its effect, so a
redelivered event is a no-op. Handlers live in :mod:`pazira_api.events.handlers`.
"""

import json
import signal
from collections.abc import Awaitable, Callable
from typing import Any

import anyio
import structlog
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.db import system_session
from pazira_api.events import aside
from pazira_api.events.delivery import core_says
from pazira_api.models.platform import ProcessedEvent
from pazira_api.observability import EVENTS_SET_ASIDE
from pazira_api.runtime import Runtime, build_runtime
from pazira_api.settings import get_settings
from pazira_common.cloudevents import loads
from pazira_common.logs import configure_logging

log = structlog.get_logger()

CONSUMER = "pazira-api"

type Handler = Callable[[AsyncSession, Runtime, dict[str, Any]], Awaitable[None]]


async def handle(runtime: Runtime, handlers: dict[str, Handler], raw: bytes) -> bool:
    """Process one event; returns False if it was a duplicate or has no handler."""
    event = loads(raw)
    handler = handlers.get(event["type"])
    if handler is None:
        return False
    async with system_session(runtime.sessionmaker) as session:
        inserted = await session.execute(
            insert(ProcessedEvent)
            .values(id=event["id"], consumer=CONSUMER)
            .on_conflict_do_nothing()
            .returning(ProcessedEvent.id)
        )
        if inserted.scalar_one_or_none() is None:
            return False
        await handler(session, runtime, event)
    log.info("event_processed", type=event["type"], event_id=event["id"])
    return True


ATTEMPTS = 5


async def process(
    runtime: Runtime,
    handlers: dict[str, Handler],
    record: Any,
    *,
    stop: anyio.Event,
    pause: float = 0.5,
) -> bool:
    """One event of the bus, until it is dealt with. While Core or the database is away it waits;
    one that Core refuses for good, or that fails ``ATTEMPTS`` times for a reason of its own, is set
    aside with an error in the log and a row in the outbox (``events.aside``), so that it never
    holds up the others. ``False``: told to stop before it was dealt with, so it must be read
    again."""
    failures = 0
    while not stop.is_set():
        try:
            await handle(runtime, handlers, record.value)
        except Exception as exc:
            verdict = core_says(exc)
            failures += verdict not in ("away", "refused")
            about = {"topic": record.topic, "partition": record.partition, "offset": record.offset}
            if verdict == "refused" or failures >= ATTEMPTS:
                try:
                    kind = await aside.keep(runtime.sessionmaker, record.topic, record.value)
                except Exception:  # without its row it would be lost: it is read again
                    log.exception("event_not_kept", **about)
                else:
                    log.error(  # noqa: TRY400
                        "event_set_aside", verdict=verdict, kind=kind, exc_info=exc, **about
                    )
                    EVENTS_SET_ASIDE.labels(record.topic).inc()
                    return True
            log.warning("event_waits", verdict=verdict, error=type(exc).__name__, **about)
            with anyio.move_on_after(pause):
                await stop.wait()
            pause = min(pause * 2, 30)
        else:
            return True
    return False


AGAIN_SECONDS = 60


async def again(runtime: Runtime, handlers: dict[str, Handler]) -> int:
    """What was set aside and is open: requests about a person's data, and rows sent again."""

    async def event(raw: bytes) -> None:
        await handle(runtime, handlers, raw)

    async def answer(raw: bytes) -> None:
        await runtime.platform.report_dsr_result(**json.loads(raw))

    return await aside.try_again(
        runtime.sessionmaker, {aside.INCOMING: event, aside.ANSWERS: answer}
    )


async def main() -> None:  # pragma: no cover - exercised against Kafka in the compose e2e stack
    from aiokafka import AIOKafkaConsumer

    from pazira_api.events.handlers import HANDLERS, TOPICS

    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.kafka_bootstrap is None:
        log.warning("consumer_disabled", reason="PAZIRA_KAFKA_BOOTSTRAP is not set")
        return
    runtime = build_runtime(settings)
    handlers, topics = dict(HANDLERS), list(TOPICS)
    if settings.legacy_hire_events:  # the previous Core's per-product hire events (ADR 0019)
        from pazira_api.events import legacy

        handlers.update(legacy.HANDLERS)
        topics.extend(legacy.TOPICS)
    consumer = AIOKafkaConsumer(
        *topics,
        bootstrap_servers=settings.kafka_bootstrap,
        group_id=CONSUMER,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    await consumer.start()
    stop = anyio.Event()
    try:
        async with anyio.create_task_group() as tg:

            async def watch_signals() -> None:
                with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
                    async for _ in signals:
                        stop.set()
                        return

            tg.start_soon(watch_signals)
            due = 0.0
            while not stop.is_set():
                if anyio.current_time() >= due:
                    due = anyio.current_time() + AGAIN_SECONDS
                    try:
                        await again(runtime, handlers)
                    except Exception:
                        log.exception("set_aside_not_tried")
                batch = await consumer.getmany(timeout_ms=500, max_records=100)
                records = [record for found in batch.values() for record in found]
                for record in records:
                    if not await process(runtime, handlers, record, stop=stop):
                        break
                else:
                    if records:
                        await consumer.commit()
            tg.cancel_scope.cancel()
    finally:
        await consumer.stop()
        await runtime.platform.aclose()


if __name__ == "__main__":
    anyio.run(main)
