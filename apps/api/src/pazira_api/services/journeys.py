"""Activities of the onboarding journey, run by ``pazira-journeys`` when a durable timer is due.

Each activity re-reads the current state and does nothing when it no longer applies (the task is
done, the document arrived, the decision is recorded), so a timer that fires twice or late is
harmless. Messages carry an idempotency key from (new hire, kind, due time) and respect quiet
hours through Core ``comms``. Nothing here ever records a probation decision.
"""

from datetime import date, timedelta
from typing import Any

import structlog
from sqlalchemy import func, select, update

from pazira_api.models import (
    AgendaItem,
    BulkSendBatch,
    Contract,
    Document,
    ExportJob,
    JourneyTimer,
    NewHire,
    Task,
)
from pazira_api.runtime import Runtime, bypass, tenant_ctx
from pazira_api.services import checkins, contracts, exports, lifecycle, notify, probation
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx

log = structlog.get_logger()

MAX_ATTEMPTS = 5


async def run_timer(ctx: Ctx, timer: JourneyTimer) -> str:
    """Run one timer; returns what happened (for logs and tests)."""
    hire = await ctx.session.get(NewHire, timer.new_hire_id)
    if hire is None or hire.status == "withdrawn":
        return "skipped"
    payload: dict[str, Any] = timer.payload or {}
    kind = timer.kind
    if kind == "task_reminder":
        return await _task_reminder(ctx, hire, payload["task_id"], int(payload.get("offset", 0)))
    if kind == "task_escalation":
        return await _task_escalation(ctx, hire, payload["task_id"])
    if kind == "doc_reminder":
        return await _doc_reminder(ctx, hire, payload["document_id"], int(payload["attempt"]))
    if kind == "readiness_digest":
        return await _readiness_digest(ctx, hire)
    if kind == "welcome_message":
        return await _welcome(ctx, hire)
    if kind == "first_day":
        return await _first_day(ctx, hire)
    if kind == "checkin_open":
        opened = await checkins.open_checkins(
            ctx, hire, payload["milestone"], date.fromisoformat(payload["opens_on"])
        )
        return f"opened:{len(opened)}"
    if kind == "checkin_reminder":
        return f"reminded:{await checkins.remind_open(ctx, hire, payload['milestone'])}"
    if kind == "checkin_close":
        return f"closed:{await checkins.close_due(ctx, hire, payload['milestone'])}"
    if kind == "probation_alert":
        await probation.alert(ctx, hire, int(payload["days_before"]))
        return "alerted"
    if kind == "probation_due":
        await probation.escalate_due(ctx, hire)
        return "escalated"
    log.warning("unknown_timer", kind=kind)
    return "unknown"


async def _task_reminder(ctx: Ctx, hire: NewHire, task_id: str, offset: int) -> str:
    task = await ctx.session.get(Task, task_id)
    if task is None or task.status != "pending" or not task.active or not task.assignee_user_id:
        return "skipped"
    if task.owner_role == "new_hire" and hire.consented_at is None:
        return "skipped"
    await notify.send(
        ctx.platform,
        template="task_due" if offset <= 0 else "task_overdue",
        org_id=ctx.tenant_id,
        user_id=task.assignee_user_id,
        channels=["in_app", "email", "bale"],
        data={
            "task_title": task.title_fa,
            "new_hire_name": hire.name_fa,
            "due_date": task.due_date.isoformat() if task.due_date else None,
            "link": f"{str(ctx.settings.web_url).rstrip('/')}/tasks/{task.id}",
        },
        key=f"task-reminder:{task.id}:{offset}:{task.due_date}",
    )
    return "reminded"


async def _task_escalation(ctx: Ctx, hire: NewHire, task_id: str) -> str:
    """After 3 working days late: to the manager of the person responsible, or HR."""
    task = await ctx.session.get(Task, task_id)
    if task is None or task.status != "pending" or not task.active:
        return "skipped"
    target = hire.manager_user_id if task.owner_role not in {"manager", "hr"} else hire.created_by
    if not target or target.startswith("service:") or target == task.assignee_user_id:
        target = hire.created_by
    task.escalation_level = max(task.escalation_level, 1)
    if target and not target.startswith("service:"):
        await notify.send(
            ctx.platform,
            template="task_escalated",
            org_id=ctx.tenant_id,
            user_id=target,
            channels=["in_app", "email"],
            data={
                "task_title": task.title_fa,
                "new_hire_name": hire.name_fa,
                "due_date": task.due_date.isoformat() if task.due_date else None,
                "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}/tasks",
            },
            key=f"task-escalation:{task.id}:{task.due_date}",
        )
    return "escalated"


async def _doc_reminder(ctx: Ctx, hire: NewHire, document_id: str, attempt: int) -> str:
    doc = await ctx.session.get(Document, document_id)
    if doc is None or doc.status not in {"requested", "rejected"} or hire.consented_at is None:
        return "skipped"
    await notify.send(
        ctx.platform,
        template="document_missing",
        org_id=ctx.tenant_id,
        user_id=hire.resana_user_id,
        phone=None if hire.resana_user_id else ctx.dec(hire.mobile_cipher),
        locale=hire.language,
        channels=["sms", "email"],
        data={
            "company": await org.company_name(ctx.session, ctx.tenant_id),
            "document_title": doc.title_fa,
            "link": f"{str(ctx.settings.portal_url).rstrip('/')}/documents",
        },
        key=f"doc-reminder:{doc.id}:{attempt}",
    )
    return "reminded"


async def _readiness_digest(ctx: Ctx, hire: NewHire) -> str:
    """Three days before the start: what is missing, for HR."""
    await lifecycle.refresh_readiness(ctx, hire)
    if not hire.created_by or hire.created_by.startswith("service:"):
        return "no_recipient"
    await notify.send(
        ctx.platform,
        template="readiness_digest",
        org_id=ctx.tenant_id,
        user_id=hire.created_by,
        channels=["in_app", "email"],
        data={
            "new_hire_name": hire.name_fa,
            "start_date": hire.start_date.isoformat(),
            "status": hire.readiness,
            "gaps": [g["code"] for g in hire.readiness_gaps],
            "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}",
        },
        key=f"readiness:{hire.id}:{hire.start_date}",
    )
    return hire.readiness


async def _welcome(ctx: Ctx, hire: NewHire) -> str:
    """Two days before the start: time, address and the buddy's name."""
    first = (
        await ctx.session.scalars(
            select(AgendaItem)
            .where(AgendaItem.new_hire_id == hire.id, AgendaItem.published_at.is_not(None))
            .order_by(AgendaItem.starts_at)
            .limit(1)
        )
    ).first()
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    employer = org.section(row, "employer")
    workplace = next(
        (w for w in employer.get("workplaces", []) if w.get("id") == hire.workplace_id), None
    )
    names = {m.user_id: m.name for m in await ctx.platform.org_members(ctx.tenant_id)}
    await notify.send(
        ctx.platform,
        template="welcome_before_start",
        org_id=ctx.tenant_id,
        user_id=hire.resana_user_id,
        phone=None if hire.resana_user_id else ctx.dec(hire.mobile_cipher),
        locale=hire.language,
        channels=["sms", "email"],
        data={
            "company": employer.get("legal_name") or "",
            "start_date": hire.start_date.isoformat(),
            "time": first.starts_at.isoformat() if first else None,
            "address": (workplace or {}).get("address") or employer.get("address") or None,
            "buddy_name": names.get(hire.buddy_user_id or ""),
            "link": f"{str(ctx.settings.portal_url).rstrip('/')}/first-week",
        },
        key=f"welcome:{hire.id}:{hire.start_date}",
    )
    return "sent"


async def _first_day(ctx: Ctx, hire: NewHire) -> str:
    await lifecycle.advance_status(ctx, hire)
    for user_id in {hire.manager_user_id, hire.buddy_user_id} - {None}:
        await notify.send(
            ctx.platform,
            template="first_day",
            org_id=ctx.tenant_id,
            user_id=user_id,
            channels=["in_app", "bale"],
            data={
                "new_hire_name": hire.name_fa,
                "position_title": hire.position_title,
                "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}",
            },
            key=f"first-day:{hire.id}:{hire.start_date}:{user_id}",
        )
    await lifecycle.replan(ctx, hire)
    return hire.status


# --- the worker's polling loop -------------------------------------------------------------------


async def run_due(runtime: Runtime, batch: int = 50) -> int:
    """Claim due timers (``SKIP LOCKED``, so several workers never run the same one), run each
    inside its organisation, and retry failures with backoff up to five times."""
    handled = 0
    async with runtime.sessionmaker() as session, session.begin():
        await bypass(session)
        timers = (
            await session.scalars(
                select(JourneyTimer)
                .where(JourneyTimer.status == "scheduled", JourneyTimer.due_at <= runtime.clock())
                .order_by(JourneyTimer.due_at)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for timer in timers:
            try:
                async with session.begin_nested():
                    ctx = await tenant_ctx(runtime, session, timer.tenant_id)
                    outcome = await run_timer(ctx, timer)
                    await bypass(session)
                timer.status, timer.fired_at = "fired", runtime.clock()
                log.info("timer_fired", kind=timer.kind, outcome=outcome, key=timer.key)
            except Exception as exc:
                await bypass(session)
                timer.attempts += 1
                timer.last_error = f"{type(exc).__name__}: {exc}"[:500]
                if timer.attempts >= MAX_ATTEMPTS:
                    timer.status = "failed"
                    log.exception("timer_failed", kind=timer.kind, key=timer.key)
                else:
                    timer.due_at = runtime.clock() + timedelta(minutes=2**timer.attempts)
            handled += 1
    return handled


async def run_housekeeping(runtime: Runtime) -> dict[str, int]:
    """Work queued by the API: PDFs still to render, confirmed bulk sends and exports."""
    counts = {"rendered": 0, "batches": 0, "exports": 0}
    async with runtime.sessionmaker() as session, session.begin():
        await bypass(session)
        queued = (
            await session.scalars(
                select(Contract)
                .where(
                    Contract.status == "approved",
                    Contract.pdf_status == "queued",
                    Contract.body_cipher.is_not(None),
                )
                .limit(20)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for contract in queued:
            ctx = await tenant_ctx(runtime, session, contract.tenant_id)
            if await contracts.render_pdf(ctx, contract):
                counts["rendered"] += 1
            await bypass(session)
        batches = (
            await session.scalars(
                select(BulkSendBatch)
                .where(BulkSendBatch.status == "queued")
                .limit(2)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for batch in batches:
            ctx = await tenant_ctx(runtime, session, batch.tenant_id)
            await contracts.bulk_process(ctx, batch)
            counts["batches"] += 1
            await bypass(session)
        jobs = (
            await session.scalars(
                select(ExportJob)
                .where(ExportJob.status == "queued")
                .limit(2)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for job in jobs:
            ctx = await tenant_ctx(runtime, session, job.tenant_id)
            await exports.run_job(ctx, job)
            counts["exports"] += 1
            await bypass(session)
    return counts


async def journey_state(ctx: Ctx, hire_id: str) -> dict[str, Any]:
    """Ops view (``/v1/ops/journeys``): metadata only, no personal data."""
    hire = await ctx.session.get(NewHire, hire_id)
    if hire is None:
        return {"new_hire_id": hire_id, "found": False}
    timers = (
        await ctx.session.scalars(
            select(JourneyTimer)
            .where(JourneyTimer.new_hire_id == hire_id)
            .order_by(JourneyTimer.due_at)
        )
    ).all()
    tasks = dict(
        (
            await ctx.session.execute(
                select(Task.status, func.count())
                .where(Task.new_hire_id == hire_id)
                .group_by(Task.status)
            )
        ).all()
    )
    return {
        "new_hire_id": hire_id,
        "found": True,
        "status": hire.status,
        "start_date": hire.start_date,
        "tasks": {k: int(v) for k, v in tasks.items()},
        "timers": [
            {
                "kind": t.kind,
                "due_at": t.due_at,
                "status": t.status,
                "attempts": t.attempts,
                "last_error": t.last_error,
            }
            for t in timers
        ],
    }


async def repair(ctx: Ctx, hire_id: str) -> dict[str, Any]:
    """Re-plan timers and re-create missing template tasks, idempotently."""
    hire = await lifecycle.get_hire(ctx, hire_id, for_update=True)
    await ctx.session.execute(
        update(JourneyTimer)
        .where(JourneyTimer.new_hire_id == hire.id, JourneyTimer.status == "failed")
        .values(status="cancelled")
    )
    template = await lifecycle.pick_template(ctx, hire, hire.onboarding_template_id)
    created = await lifecycle.materialize_tasks(ctx, hire, template) if not hire.needs_review else 0
    from pazira_api.services.onboarding import open_gates

    gates = await open_gates(ctx, hire)
    if gates:
        await lifecycle.activate_gate(ctx, hire, gates)
    planned = await lifecycle.replan(ctx, hire)
    ctx.audit("ops.journey_repair", hire.id, tasks_created=created, timers=planned)
    return {"tasks_created": created, "timers_planned": planned}
