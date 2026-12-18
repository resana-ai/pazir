"""The team calendar: what happens on which day — first days, contract signing deadlines,
check-ins, the end of probation and the tasks that fall due.

One read behind the panel's month view, the ``.ics`` download and the MCP tool. HR sees the
organisation; a manager sees their own team and the tasks they may see in the task list. A kind
is only included when the caller's token carries that resource's read scope. Dates and statuses
only: no wage, no document and no answer of a check-in ever reaches a calendar.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, func, select

from pazira_api.domain.calendar import TEHRAN, at_tehran
from pazira_api.errors import Problem
from pazira_api.ics import IcsEvent, calendar
from pazira_api.models import (
    CheckIn,
    Contract,
    Holiday,
    JourneyTimer,
    NewHire,
    ProbationReview,
    Task,
)
from pazira_api.services import lifecycle, onboarding
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx

# In the order a day lists them.
KINDS = ("start", "signing_deadline", "check_in", "probation_due", "tasks_due")
SCOPE_OF = {
    "start": "pazira.new_hires:read",
    "signing_deadline": "pazira.contracts:read",
    "check_in": "pazira.checkins:read",
    "probation_due": "pazira.probation:read",
    "tasks_due": "pazira.tasks:read",
}
MAX_DAYS = 62
BEFORE_START = frozenset({"draft", "invited", "offer_accepted", "contract_signed", "preboarding"})
AWAITING_SIGNATURE = ("sent", "employee_signed")
UNDECIDED = frozenset({"scheduled", "open", "awaiting_decision"})


def allowed_kinds(ctx: Ctx, kinds: Iterable[str] | None = None) -> list[str]:
    """The kinds asked for (all by default) that this token may read."""
    wanted = set(kinds) if kinds else set(KINDS)
    unknown = sorted(wanted - set(KINDS))
    if unknown:
        raise Problem(
            422, "validation-error", f"Unknown kind: {', '.join(unknown)}", allowed=list(KINDS)
        )
    return [k for k in KINDS if k in wanted and SCOPE_OF[k] in ctx.principal.scopes]


def _team(ctx: Ctx) -> list[ColumnElement[bool]]:
    """Whose days this person sees: everyone for HR, otherwise the people they manage."""
    conditions: list[ColumnElement[bool]] = [NewHire.status != "withdrawn"]
    if not ctx.access.hr:
        conditions.append(NewHire.manager_user_id == ctx.actor)
    return conditions


def _event(kind: str, day: date, hire: NewHire | None = None, **extra: Any) -> dict[str, Any]:
    return {
        "kind": kind,
        "day": day,
        "new_hire_id": hire.id if hire else None,
        "name_fa": hire.name_fa if hire else None,
        "position_title": hire.position_title if hire else None,
        "status": None,
        "readiness": None,
        "ref_id": None,
        "milestone": None,
        "count": None,
        "overdue": False,
        **extra,
    }


async def _starts(ctx: Ctx, first: date, last: date) -> list[dict[str, Any]]:
    rows = (
        await ctx.session.scalars(
            select(NewHire).where(*_team(ctx), NewHire.start_date.between(first, last))
        )
    ).all()
    return [
        _event(
            "start",
            h.start_date,
            h,
            status=h.status,
            readiness=h.readiness if h.status in BEFORE_START else None,
            ref_id=h.id,
        )
        for h in rows
    ]


async def _signing_deadlines(
    ctx: Ctx, first: date, last: date, today: date
) -> list[dict[str, Any]]:
    rows = (
        await ctx.session.execute(
            select(Contract, NewHire)
            .join(NewHire, NewHire.id == Contract.new_hire_id)
            .where(
                *_team(ctx),
                Contract.status.in_(AWAITING_SIGNATURE),
                Contract.signing_deadline.between(first, last),
            )
        )
    ).all()
    return [
        _event(
            "signing_deadline",
            contract.signing_deadline,
            hire,
            status=contract.status,
            ref_id=contract.id,
            overdue=contract.signing_deadline < today,
        )
        for contract, hire in rows
        if contract.signing_deadline is not None
    ]


async def _check_ins(ctx: Ctx, first: date, last: date, today: date) -> list[dict[str, Any]]:
    """Open forms on the day they close, and the ones still to come on the day they open."""
    open_rows = (
        await ctx.session.execute(
            select(CheckIn, NewHire)
            .join(NewHire, NewHire.id == CheckIn.new_hire_id)
            .where(*_team(ctx), CheckIn.status == "open", CheckIn.closes_on.between(first, last))
        )
    ).all()
    waiting: dict[tuple[str, str], dict[str, Any]] = {}
    for row, hire in open_rows:
        event = waiting.setdefault(
            (hire.id, row.milestone),
            _event(
                "check_in",
                row.closes_on,
                hire,
                status="open",
                milestone=row.milestone,
                count=0,
                overdue=row.closes_on < today,
            ),
        )
        event["count"] += 1
    planned = (
        await ctx.session.execute(
            select(JourneyTimer, NewHire)
            .join(NewHire, NewHire.id == JourneyTimer.new_hire_id)
            .where(
                *_team(ctx),
                JourneyTimer.kind == "checkin_open",
                JourneyTimer.status == "scheduled",
                JourneyTimer.due_at >= at_tehran(first, 0),
                JourneyTimer.due_at < at_tehran(last + timedelta(days=1), 0),
            )
        )
    ).all()
    coming = [
        _event(
            "check_in",
            timer.due_at.astimezone(TEHRAN).date(),
            hire,
            status="planned",
            milestone=str(timer.payload.get("milestone") or ""),
        )
        for timer, hire in planned
    ]
    return [*waiting.values(), *coming]


async def _probation(ctx: Ctx, first: date, last: date, today: date) -> list[dict[str, Any]]:
    rows = (
        await ctx.session.execute(
            select(ProbationReview, NewHire)
            .join(NewHire, NewHire.id == ProbationReview.new_hire_id)
            .where(
                *_team(ctx),
                ProbationReview.status != "cancelled",
                ProbationReview.due_date.between(first, last),
            )
        )
    ).all()
    return [
        _event(
            "probation_due",
            review.due_date,
            hire,
            status=review.status,
            ref_id=review.id,
            overdue=review.status in UNDECIDED and review.due_date < today,
        )
        for review, hire in rows
    ]


async def _tasks(ctx: Ctx, first: date, last: date, today: date) -> list[dict[str, Any]]:
    """How many open tasks fall due on each day; the task list has the tasks themselves."""
    stmt = (
        onboarding.task_query(ctx, {})
        .where(Task.status == "pending", Task.active.is_(True), Task.due_date.between(first, last))
        .with_only_columns(Task.due_date, func.count())
        .group_by(Task.due_date)
    )
    return [
        _event("tasks_due", day, count=int(count), overdue=day < today)
        for day, count in (await ctx.session.execute(stmt)).all()
        if day is not None
    ]


async def build(
    ctx: Ctx, first: date, last: date, kinds: Iterable[str] | None = None
) -> dict[str, Any]:
    if last < first:
        raise Problem(422, "validation-error", "The window ends before it starts")
    if (last - first).days >= MAX_DAYS:
        raise Problem(422, "validation-error", f"A window is at most {MAX_DAYS} days")
    included = allowed_kinds(ctx, kinds)
    today = lifecycle.today_of(ctx)
    events: list[dict[str, Any]] = []
    if "start" in included:
        events += await _starts(ctx, first, last)
    if "signing_deadline" in included:
        events += await _signing_deadlines(ctx, first, last, today)
    if "check_in" in included:
        events += await _check_ins(ctx, first, last, today)
    if "probation_due" in included:
        events += await _probation(ctx, first, last, today)
    if "tasks_due" in included:
        events += await _tasks(ctx, first, last, today)
    events.sort(key=lambda e: (e["day"], KINDS.index(e["kind"]), e["name_fa"] or ""))
    counts: Counter[str] = Counter()
    for event in events:
        counts[event["kind"]] += event["count"] if event["kind"] == "tasks_due" else 1
    work_calendar = await org.work_calendar(ctx.session, ctx.tenant_id)
    holidays = (
        await ctx.session.scalars(
            select(Holiday).where(Holiday.day.between(first, last)).order_by(Holiday.day)
        )
    ).all()
    return {
        "from": first,
        "to": last,
        "today": today,
        "kinds": included,
        "weekend": sorted(work_calendar.weekend),
        "holidays": [{"day": h.day, "title": h.title, "kind": h.kind} for h in holidays],
        "events": events,
        "counts": {kind: counts.get(kind, 0) for kind in included},
    }


TITLES = {
    "fa": {
        "calendar": "تقویم پذیرا",
        "start": "اولین روز کاری — {name}",
        "signing_deadline": "مهلت امضای قرارداد — {name}",
        "check_in_planned": "چک‌این روز {days} — {name}",
        "check_in_open": "مهلت پاسخ به چک‌این روز {days} — {name}",
        "probation_due": "پایان دوره‌ی آزمایشی — {name}",
        "tasks_due": "{count} کار در سررسید",
    },
    "en": {
        "calendar": "Pazira calendar",
        "start": "First day — {name}",
        "signing_deadline": "Contract signing deadline — {name}",
        "check_in_planned": "Day-{days} check-in — {name}",
        "check_in_open": "Day-{days} check-in closes — {name}",
        "probation_due": "End of probation — {name}",
        "tasks_due": "{count} tasks due",
    },
}


PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _summary(event: dict[str, Any], language: str) -> str:
    """One line for a calendar application, with Persian digits in Persian."""
    persian = language != "en"
    titles = TITLES["fa" if persian else "en"]
    key = event["kind"]
    if key == "check_in":
        key = "check_in_open" if event["status"] == "open" else "check_in_planned"
    days, count = str(event["milestone"] or "").lstrip("d"), str(event["count"] or 0)
    if persian:
        days, count = days.translate(PERSIAN_DIGITS), count.translate(PERSIAN_DIGITS)
    return titles[key].format(name=event["name_fa"] or "", days=days, count=count)


def _link(event: dict[str, Any], web_url: str) -> str:
    base = web_url.rstrip("/")
    hire = event["new_hire_id"]
    return {
        "start": f"{base}/new-hires/{hire}",
        "signing_deadline": f"{base}/new-hires/{hire}/contract",
        "check_in": f"{base}/new-hires/{hire}/check-ins",
        "probation_due": f"{base}/probation/{event['ref_id']}",
        "tasks_due": f"{base}/tasks",
    }[event["kind"]]


def ics(data: dict[str, Any], *, language: str, web_url: str, now: datetime) -> str:
    """The same days as all-day events, for any calendar application."""
    titles = TITLES["en" if language == "en" else "fa"]
    events = [
        IcsEvent(
            uid="-".join(
                str(part)
                for part in (
                    event["kind"],
                    event["ref_id"] or event["new_hire_id"] or "org",
                    event["milestone"] or event["status"] or "due",
                    event["day"].isoformat(),
                )
            )
            + "@pazira.resana.ai",
            summary=_summary(event, language),
            start=event["day"],
            url=_link(event, web_url),
        )
        for event in data["events"]
    ]
    return calendar(titles["calendar"], events, now)
