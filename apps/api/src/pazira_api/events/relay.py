"""Outbox relay: publish committed events to Kafka in order, then mark them (``python -m
pazira_api.events.relay``). Audit lines go to the organisation's audit log in Core (``POST
/audit/events``), in the same order.
"""

import signal
from typing import Protocol

import anyio
import structlog
from sqlalchemy import select

from pazira_api.db import SessionMaker, create_sessionmaker, system_session
from pazira_api.events.aside import OWN
from pazira_api.events.delivery import beyond_repair, core_says, deliver, kafka_says
from pazira_api.events.outbox import AUDIT_TOPIC
from pazira_api.models.platform import OutboxEvent
from pazira_api.platform import Platform
from pazira_api.settings import get_settings
from pazira_common.cloudevents import loads
from pazira_common.logs import configure_logging

log = structlog.get_logger()


class Producer(Protocol):
    async def send_and_wait(
        self, topic: str, value: bytes, key: bytes, headers: list[tuple[str, bytes]]
    ) -> object: ...


async def relay_once(
    sessionmaker: SessionMaker, producer: Producer, platform: Platform, batch: int = 200
) -> int:
    """Publish due events, and hand due audit lines to Core. Each has its own transaction: while
    Core is away the lines wait in the outbox and the events of everybody still go out."""
    due = select(OutboxEvent).where(
        OutboxEvent.published_at.is_(None), OutboxEvent.topic.not_in(OWN)
    )

    async def publish(event: OutboxEvent) -> None:
        await producer.send_and_wait(
            event.topic,
            value=event.payload,
            key=event.key.encode(),
            headers=[("content-type", b"application/cloudevents+json")],
        )

    async def record(event: OutboxEvent) -> None:
        await platform.record_audit(loads(event.payload))

    async with system_session(sessionmaker) as session:
        sent, failed = await deliver(
            session, due.where(OutboxEvent.topic != AUDIT_TOPIC), publish, kafka_says, batch
        )
    async with system_session(sessionmaker) as session:
        recorded, _ = await deliver(
            session, due.where(OutboxEvent.topic == AUDIT_TOPIC), record, core_says, batch
        )
    if failed is not None and beyond_repair(failed):
        raise failed
    return sent + recorded


async def main() -> None:  # pragma: no cover - exercised against Kafka in the compose e2e stack
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.kafka_bootstrap is None:
        log.warning("relay_disabled", reason="PAZIRA_KAFKA_BOOTSTRAP is not set")
        return
    from aiokafka import AIOKafkaProducer

    from pazira_api.platform.http import HttpPlatform

    engine, sessionmaker = create_sessionmaker(
        str(settings.database_url),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    platform = HttpPlatform(settings)
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap, enable_idempotence=True, acks="all"
    )
    stop = anyio.Event()
    await producer.start()
    try:
        async with anyio.create_task_group() as tg:

            async def watch_signals() -> None:
                with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
                    async for _ in signals:
                        stop.set()
                        return

            tg.start_soon(watch_signals)
            while not stop.is_set():
                sent = await relay_once(sessionmaker, producer, platform)
                if sent == 0:
                    with anyio.move_on_after(0.5):
                        await stop.wait()
            tg.cancel_scope.cancel()
    finally:
        await producer.stop()
        await platform.aclose()
        await engine.dispose()


if __name__ == "__main__":
    anyio.run(main)
