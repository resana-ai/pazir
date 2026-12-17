"""What was set aside stays in the outbox, where a person can find it and send it again.

The row keeps its content and the mark ``refused`` (``/metrics`` counts the marks, the alerts ring):

- ``entry``: refused for good, or broken. It is out of the way until somebody clears the mark.
- ``deletion``: about the deletion or export of a person's data. An audit entry is out of the way as
  well, but a request of Core and our answer to it stay open, and are tried again every minute.

An event from the bus that could not be handled is kept here as well, under the topic ``incoming``.
"""

import hashlib
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.db import SessionMaker, system_session, utcnow
from pazira_api.events.delivery import core_says, first_time
from pazira_api.models.platform import OutboxEvent
from pazira_api.platform import Platform
from pazira_common.ids import new_id

log = structlog.get_logger()

INCOMING = "incoming"
ANSWERS = "core-dsr-answers"
# rows that are worked on here; they never go on the bus
OWN = (INCOMING, ANSWERS)
PRIVACY_EVENTS = frozenset({"core.dsr.requested", "core.user.deleted"})
PRIVACY_TOPICS = frozenset({"core.dsr", "core.user"})

type Act = Callable[[bytes], Awaitable[object]]


def _read(payload: bytes) -> dict[str, Any]:
    try:
        event = json.loads(payload)
    except ValueError:
        return {}
    return event if isinstance(event, dict) else {}


async def keep(sessionmaker: SessionMaker, topic: str, payload: bytes) -> str:
    """Store an event of the bus that could not be handled. Returns its mark."""
    event = _read(payload)
    private = event["type"] in PRIVACY_EVENTS if event.get("type") else topic in PRIVACY_TOPICS
    mark = "deletion" if private else "entry"
    row = insert(
        OutboxEvent
    ).values(
        id="in_" + hashlib.sha256(payload).hexdigest()[:32],  # read twice, it is still one row
        topic=INCOMING,
        key=str(event.get("subject") or topic)[:80],
        payload=payload,
        created_at=utcnow(),
        published_at=None if private else utcnow(),
        refused=mark,
    )
    async with system_session(sessionmaker) as session:
        await session.execute(
            row.on_conflict_do_update(
                index_elements=[OutboxEvent.id],
                set_={"refused": mark, "published_at": row.excluded.published_at},
            )
        )
    return mark


async def answer(session: AsyncSession, platform: Platform, **result: Any) -> None:
    """Tell Core what became of a data request. The deletion itself never waits for this: an answer
    that Core does not take now is stored with it, and sent until Core takes it."""
    try:
        await platform.report_dsr_result(**result)
    except Exception as exc:
        verdict = core_says(exc)
        dsr_id = str(result["dsr_id"])
        log.error("dsr_answer_waits", dsr_id=dsr_id, verdict=verdict, error=type(exc).__name__)  # noqa: TRY400
        session.add(
            OutboxEvent(
                id=new_id("evt"),
                topic=ANSWERS,
                key=dsr_id[:80],
                payload=json.dumps(result).encode(),
                refused="deletion" if verdict != "away" else None,
            )
        )


async def try_again(sessionmaker: SessionMaker, acts: Mapping[str, Act]) -> int:
    """Everything of ``acts`` that is open: requests about a person's data and our answers to them,
    and what a person sent again. Returns how many are done now."""
    query = (
        select(OutboxEvent.id, OutboxEvent.topic, OutboxEvent.payload)
        .where(OutboxEvent.published_at.is_(None), OutboxEvent.topic.in_(acts))
        .order_by(OutboxEvent.created_at, OutboxEvent.id)
        .limit(200)
    )
    async with system_session(sessionmaker) as session:
        rows = (await session.execute(query)).all()
    done = 0
    for event_id, topic, payload in rows:
        mark: str | None = None
        try:
            await acts[topic](payload)
        except Exception as exc:
            if core_says(exc) == "away":
                continue
            private = topic == ANSWERS or _read(payload).get("type") in PRIVACY_EVENTS
            mark = "deletion" if private else "entry"
            if first_time(f"again:{event_id}"):
                log.exception("event_still_refused", event_id=event_id, topic=topic, kind=mark)
        else:
            done += 1
        change: dict[str, Any] = {
            "refused": mark,
            "published_at": None if mark == "deletion" else utcnow(),
        }
        if mark is None:
            change["payload"] = b""  # it may name the person
        async with system_session(sessionmaker) as session:
            await session.execute(
                update(OutboxEvent).where(OutboxEvent.id == event_id).values(**change)
            )
    return done
