"""The onboarding journey of one new hire as a set of durable timers (pure planning).

``plan()`` turns a snapshot of the new hire into the timers that should exist; the journeys worker
keeps the database in step (adds missing timers, cancels stale ones) whenever anything changes
— the "signals" of the product doc (contract signed, start date or manager changed, withdrawn,
probation decided). Each timer key is unique, so re-planning is idempotent, and every activity
re-checks the current state before acting. Nothing here ever decides a probation outcome.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from pazira_api.domain.calendar import WorkCalendar, at_tehran

TERMINAL = {"confirmed", "not_confirmed", "left", "withdrawn"}
CHECKIN_MILESTONES = {"d30": 30, "d60": 60, "d90": 90}


@dataclass(frozen=True)
class TaskSnapshot:
    id: str
    status: str
    due_date: date | None
    required: bool
    active: bool = True


@dataclass(frozen=True)
class DocumentSnapshot:
    id: str
    status: str
    requested_at: datetime


@dataclass(frozen=True)
class JourneySnapshot:
    new_hire_id: str
    status: str
    start_date: date
    probation_end_date: date | None = None
    probation_decided: bool = False
    tasks: list[TaskSnapshot] = field(default_factory=list)
    documents: list[DocumentSnapshot] = field(default_factory=list)
    checkin_days: tuple[int, ...] = (30, 60, 90)
    probation_alert_days: tuple[int, ...] = (14, 7)
    task_reminder_offsets: tuple[int, ...] = (-3, 0, 1)
    escalate_after_days: int = 3
    doc_reminder_days: tuple[int, ...] = (3, 10, 17)


@dataclass(frozen=True)
class Timer:
    key: str
    kind: str
    due_at: datetime
    payload: dict[str, Any] = field(default_factory=dict)


def checkin_dates(start: date, calendar: WorkCalendar, days: tuple[int, ...]) -> dict[str, date]:
    """Day 30/60/90 after the start date, moved to the next working day."""
    names = {30: "d30", 60: "d60", 90: "d90"}
    return {
        names.get(d, f"d{d}"): calendar.next_working_day(start + timedelta(days=d)) for d in days
    }


def plan(snapshot: JourneySnapshot, calendar: WorkCalendar) -> list[Timer]:
    if snapshot.status in TERMINAL:
        return []
    nh = snapshot.new_hire_id
    timers: list[Timer] = []
    started = snapshot.status in {"onboarding", "probation"}
    signed = snapshot.status in {"contract_signed", "preboarding", "onboarding", "probation"}

    for task in snapshot.tasks:
        if task.status != "pending" or not task.active or task.due_date is None:
            continue
        for offset in snapshot.task_reminder_offsets:
            day = calendar.add_working_days(task.due_date, offset) if offset else task.due_date
            timers.append(
                Timer(
                    f"task_reminder:{task.id}:{offset:+d}",
                    "task_reminder",
                    at_tehran(day, 9),
                    {"task_id": task.id, "offset": offset},
                )
            )
        escalate_on = calendar.add_working_days(task.due_date, snapshot.escalate_after_days)
        timers.append(
            Timer(
                f"task_escalation:{task.id}",
                "task_escalation",
                at_tehran(escalate_on, 10),
                {"task_id": task.id},
            )
        )

    for document in snapshot.documents:
        if document.status not in {"requested", "rejected"}:
            continue
        for index, days in enumerate(snapshot.doc_reminder_days):
            due = document.requested_at + timedelta(days=days)
            timers.append(
                Timer(
                    f"doc_reminder:{document.id}:{index}",
                    "doc_reminder",
                    at_tehran(due.date(), 10),
                    {"document_id": document.id, "attempt": index + 1},
                )
            )

    if not started:
        digest_day = calendar.previous_working_day(snapshot.start_date - timedelta(days=3))
        timers.append(
            Timer(
                f"readiness_digest:{nh}:{snapshot.start_date}",
                "readiness_digest",
                at_tehran(digest_day, 9),
                {"start_date": snapshot.start_date.isoformat()},
            )
        )
        if signed:
            timers.append(
                Timer(
                    f"welcome_message:{nh}:{snapshot.start_date}",
                    "welcome_message",
                    at_tehran(snapshot.start_date - timedelta(days=2), 10),
                    {"start_date": snapshot.start_date.isoformat()},
                )
            )
            timers.append(
                Timer(
                    f"first_day:{nh}:{snapshot.start_date}",
                    "first_day",
                    at_tehran(snapshot.start_date, 8),
                    {"start_date": snapshot.start_date.isoformat()},
                )
            )

    if signed:
        for milestone, day in checkin_dates(
            snapshot.start_date, calendar, snapshot.checkin_days
        ).items():
            timers.append(
                Timer(
                    f"checkin_open:{nh}:{milestone}",
                    "checkin_open",
                    at_tehran(day, 9),
                    {"milestone": milestone, "opens_on": day.isoformat()},
                )
            )
            timers.append(
                Timer(
                    f"checkin_reminder:{nh}:{milestone}",
                    "checkin_reminder",
                    at_tehran(calendar.add_working_days(day, 3), 9),
                    {"milestone": milestone},
                )
            )
            timers.append(
                Timer(
                    f"checkin_close:{nh}:{milestone}",
                    "checkin_close",
                    at_tehran(day + timedelta(days=14), 18),
                    {"milestone": milestone},
                )
            )

    end = snapshot.probation_end_date
    if signed and end is not None and not snapshot.probation_decided:
        timers.extend(
            Timer(
                f"probation_alert:{nh}:{end}:{days}",
                "probation_alert",
                at_tehran(end - timedelta(days=days), 9),
                {"days_before": days, "end_date": end.isoformat()},
            )
            for days in snapshot.probation_alert_days
        )
        timers.append(
            Timer(
                f"probation_due:{nh}:{end}",
                "probation_due",
                at_tehran(end, 12),
                {"end_date": end.isoformat()},
            )
        )
    return timers
