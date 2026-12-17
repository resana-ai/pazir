"""What a failed delivery says, so that one event nobody will ever take never holds up the
others, and an outage loses nothing.

- ``refused``: the receiver has read this very event and will never take it; it is set aside with
  an error in the log and a mark in the outbox (``events.aside``), which ``/metrics`` counts.
- ``record`` or ``topic``: it failed for a reason of its own; everything of that record (or topic)
  waits, in order, and the rest goes on.
- ``away`` or ``scope``: it says nothing about the event (Core or Kafka is away, our own sign-in or
  permission fails); everything waits.
"""

import json
from collections.abc import Awaitable, Callable
from typing import Literal

import httpx
import structlog
from aiokafka.errors import (
    BrokerResponseError,
    InvalidTopicError,
    KafkaError,
    KafkaTimeoutError,
    MessageSizeTooLargeError,
    NoBrokersAvailable,
    RecordTooLargeError,
    TopicAuthorizationFailedError,
    UnknownTopicOrPartitionError,
)
from sqlalchemy import Select, func
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.errors import Problem
from pazira_api.models.platform import OutboxEvent
from pazira_api.observability import EVENTS_PUBLISHED, EVENTS_SET_ASIDE

log = structlog.get_logger()

type Verdict = Literal["refused", "record", "topic", "scope", "away"]
FINAL = frozenset({400, 403, 404, 410, 413, 422})
BUSY = frozenset({401, 408, 425, 429, 502, 503, 504})
# the organisation removed Pazira or was closed (``platform.http``)
GONE = frozenset({"not-installed", "org-not-installed", "org-closed"})


_told: set[str] = set()


def first_time(event_id: str) -> bool:
    """An event that waits is tried again every half second; its log line is written once."""
    if event_id in _told:
        return False
    if len(_told) > 10_000:
        _told.clear()
    _told.add(event_id)
    return True


def kafka_says(exc: Exception) -> Verdict:
    if isinstance(exc, MessageSizeTooLargeError | RecordTooLargeError):
        return "refused"
    if isinstance(
        exc, UnknownTopicOrPartitionError | InvalidTopicError | TopicAuthorizationFailedError
    ):
        return "topic"
    if isinstance(exc, BrokerResponseError) and not exc.retriable:
        return "record"
    return "away" if isinstance(exc, KafkaError | OSError) else "record"


def core_says(exc: Exception) -> Verdict:
    """Core's own answer decides, not the 503 that the client makes of it for the pages."""
    if isinstance(exc, OSError | httpx.TransportError | OperationalError | InterfaceError):
        return "away"
    if not isinstance(exc, Problem):
        return "record"
    cause = exc.__cause__
    if exc.slug in GONE:
        return "refused"
    if isinstance(cause, httpx.HTTPStatusError):
        status = cause.response.status_code
        if cause.request.url.path.endswith("/token") or status in BUSY:
            return "away"
        if "insufficient_scope" in cause.response.headers.get("www-authenticate", ""):
            return "scope"
        return "refused" if status in FINAL else "record"
    if exc.status == 404:
        return "refused"
    return "away" if exc.status == 503 else "record"


def beyond_repair(exc: Exception) -> bool:
    """The producer itself has stopped working: only a new process helps."""
    return (
        isinstance(exc, KafkaError)
        and not exc.retriable
        and not isinstance(exc, BrokerResponseError | KafkaTimeoutError | NoBrokersAvailable)
    )


def kind_of(payload: bytes) -> str:
    """``deletion`` for an event or audit entry about erased or exported data of a person."""
    try:
        event = json.loads(payload)
        said = f"{event.get('type')} {(event.get('data') or {}).get('action')}"
    except ValueError, AttributeError:
        return "entry"
    words = ("delet", "eras", "purge", "dsr")
    return "deletion" if any(word in said for word in words) else "entry"


async def deliver(
    session: AsyncSession,
    due: Select[OutboxEvent],
    send: Callable[[OutboxEvent], Awaitable[object]],
    says: Callable[[Exception], Verdict],
    batch: int,
) -> tuple[int, Exception | None]:
    """Send the due events, oldest first. Returns how many are dealt with (sent or set aside), and
    the failure that ended the round, if one did; what was sent before it stays sent."""
    dealt = 0
    topics: set[str] = set()
    keys: set[str] = set()
    while True:
        held = len(topics) + len(keys)
        rows = (
            await session.scalars(
                due.where(OutboxEvent.topic.not_in(topics), OutboxEvent.key.not_in(keys))
                .order_by(OutboxEvent.created_at, OutboxEvent.id)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for event in rows:
            if event.topic in topics or event.key in keys:
                continue
            about = {"event_id": event.id, "topic": event.topic, "key": event.key}
            try:
                await send(event)
            except Exception as exc:
                verdict = says(exc)
                about["error"] = type(exc).__name__
                if verdict in ("away", "scope"):
                    if first_time(event.id):
                        log.warning("relay_waits", reason=verdict, **about)
                    return dealt, exc
                if verdict != "refused":
                    if first_time(event.id):
                        log.error("event_held", held=verdict, **about)  # noqa: TRY400
                    if verdict == "topic":
                        topics.add(event.topic)
                    else:
                        keys.add(event.key)
                    continue
                event.refused = kind_of(event.payload)
                log.error("event_set_aside", kind=event.refused, **about)  # noqa: TRY400
                EVENTS_SET_ASIDE.labels(event.topic).inc()
            else:
                event.refused = None
                EVENTS_PUBLISHED.labels(event.topic).inc()
            event.published_at = func.now()
            dealt += 1
        if len(topics) + len(keys) == held:
            return dealt, None
