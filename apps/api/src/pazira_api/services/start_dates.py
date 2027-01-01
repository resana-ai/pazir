"""Review and atomically apply an operational first day, leaving signatures and bookings intact."""

import hashlib
import json
from dataclasses import replace
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from pazira_api.domain.calendar import TEHRAN
from pazira_api.domain.journey import plan
from pazira_api.domain.lifecycle import WITHDRAWABLE, DomainError
from pazira_api.models import AgendaItem, Contract, NewHire, Task
from pazira_api.models.ops import JourneyTimer
from pazira_api.schemas.common import PlausibleDate
from pazira_api.services import lifecycle, new_hires
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_date: PlausibleDate
    preview_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class DueChange(BaseModel):
    id: str
    title: str
    title_en: str
    due_date: date | None
    revised: date | None


class FixedBooking(BaseModel):
    id: str
    title: str
    starts_at: datetime
    conflict: bool


class SignedTerm(BaseModel):
    id: str
    kind: str
    term_start: date | None


class StartReview(BaseModel):
    current_start_date: date
    start_date: date
    version: int
    moving: list[DueChange]
    fixed_tasks: list[DueChange]
    completed_count: int
    appointments: list[FixedBooking]
    signed: list[SignedTerm]
    reminders_moved: int
    preview_sha256: str = ""
    applied: bool = False


async def review(ctx: Ctx, hire: NewHire, body: StartRequest) -> StartReview:
    ctx.require_hr()
    ctx.human_only()
    old, new = hire.start_date, body.start_date
    if hire.status not in WITHDRAWABLE or hire.started_at or hire.consent_revoked_at:
        raise DomainError("invalid-transition", "This hire cannot be rescheduled", 409)
    if new == old or new < lifecycle.today_of(ctx):
        raise DomainError("validation-error", "Choose a different first day, today or later", 422)
    before = await new_hires.task_drafts(ctx, hire, old)
    after = await new_hires.task_drafts(ctx, hire, new)
    tasks = (
        await ctx.session.scalars(
            select(Task).where(Task.new_hire_id == hire.id).order_by(Task.id).with_for_update()
        )
    ).all()
    bookings = (
        await ctx.session.scalars(
            select(AgendaItem)
            .where(AgendaItem.new_hire_id == hire.id)
            .order_by(AgendaItem.starts_at, AgendaItem.id)
            .with_for_update()
        )
    ).all()
    signed = (
        await ctx.session.scalars(
            select(Contract)
            .where(
                Contract.new_hire_id == hire.id,
                Contract.status.in_(("employee_signed", "completed")),
            )
            .order_by(Contract.id)
            .with_for_update()
        )
    ).all()
    timers = (
        await ctx.session.scalars(
            select(JourneyTimer)
            .where(JourneyTimer.new_hire_id == hire.id, JourneyTimer.status == "scheduled")
            .order_by(JourneyTimer.key)
            .with_for_update()
        )
    ).all()
    moving: list[DueChange] = []
    fixed: list[DueChange] = []
    dates: dict[str, date] = {}
    preserve: set[str] = set()
    for task in tasks:
        if task.status != "pending":
            continue
        key = task.template_task_id or ""
        revised, pin = new_hires.deadline_after_move(task, before.get(key), after.get(key))
        if pin:
            preserve.add(task.id)
        if revised and revised != task.due_date:
            dates[task.id] = revised
        (moving if task.id in dates else fixed).append(
            DueChange(
                id=task.id,
                title=task.title_fa,
                title_en=task.title_en,
                due_date=task.due_date,
                revised=revised,
            )
        )
    snapshot = await lifecycle.journey_snapshot(ctx, hire)
    future = replace(
        snapshot,
        start_date=new,
        tasks=[replace(t, due_date=dates[t.id]) if t.id in dates else t for t in snapshot.tasks],
    )
    calendar = await org.work_calendar(ctx.session, ctx.tenant_id)
    desired = {t.key: t.due_at for t in plan(future, calendar)}
    moved_checkins = frozenset(
        timer.key
        for timer in plan(snapshot, calendar)
        if timer.kind in {"checkin_open", "checkin_reminder", "checkin_close"}
        and desired.get(timer.key) != timer.due_at
    )
    result = StartReview(
        current_start_date=old,
        start_date=new,
        version=hire.version,
        moving=moving,
        fixed_tasks=fixed,
        completed_count=sum(t.status in {"done", "completed"} for t in tasks),
        appointments=[
            FixedBooking(
                id=b.id,
                title=b.title,
                starts_at=b.starts_at,
                conflict=b.starts_at.astimezone(TEHRAN).date() < new,
            )
            for b in bookings
        ],
        signed=[SignedTerm(id=c.id, kind=c.kind, term_start=c.term_start) for c in signed],
        reminders_moved=sum(
            desired.get(t.key) != t.due_at
            for t in timers
            if t.payload.get("task_id") in dates
            or t.key in moved_checkins
            or t.kind in {"readiness_digest", "welcome_message", "first_day"}
        ),
    )
    # Recompute on confirmation under the same locks. Child edits do not always bump the hire.
    state = [
        ctx.tenant_id,
        ctx.actor,
        hire.id,
        result.model_dump(mode="json"),
        [(c.id, c.sha256) for c in signed],
        [(t.key, t.due_at) for t in timers],
        desired,
    ]
    result.preview_sha256 = hashlib.sha256(
        json.dumps(state, default=str, sort_keys=True).encode()
    ).hexdigest()
    if not body.preview_sha256:
        return result
    if body.preview_sha256 != result.preview_sha256:
        raise DomainError("review-stale", "The first week changed. Review it again.", 409)
    for task in tasks:
        if task.id in dates:
            task.due_date = dates[task.id]
            task.version += 1
        elif task.id in preserve:
            task.due_date_fixed = True
            task.version += 1
    hire.start_date = new
    hire.version += 1
    await ctx.session.flush()
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire, moved_tasks=frozenset(dates), moved_checkins=moved_checkins)
    ctx.audit(
        "new_hire.rescheduled",
        hire.id,
        previous_start_date=old.isoformat(),
        start_date=new.isoformat(),
        tasks=len(dates),
        preview_sha256=result.preview_sha256,
    )
    ref = hire.source_ref or {}
    if (
        hire.source == "kadr"
        and hire.consent_grant_id
        and ref.get("product") == "kadr"
        and ref.get("ref_id")
    ):
        ctx.emit(
            "pazira.new_hire.rescheduled",
            hire.id,
            {
                "tenant_id": ctx.tenant_id,
                "new_hire_id": hire.id,
                "source_ref": {"product": "kadr", "ref_id": ref["ref_id"]},
                "version": hire.version,
                "previous_start_date": old.isoformat(),
                "start_date": new.isoformat(),
            },
            key=hire.id,
        )
    await ctx.session.flush()
    return result.model_copy(update={"applied": True, "version": hire.version})
