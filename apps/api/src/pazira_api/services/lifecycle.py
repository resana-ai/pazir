"""What happens around a new hire whatever triggered it: tasks by gate, readiness, status over
time, onboarding completion and journey re-planning. Used by the API and the journeys worker."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import and_, func, select, update
from sqlalchemy.dialects.postgresql import insert

from pazira_api.domain.calendar import TEHRAN, tehran_today
from pazira_api.domain.journey import DocumentSnapshot, JourneySnapshot, TaskSnapshot, plan
from pazira_api.domain.lifecycle import DomainError, ensure
from pazira_api.domain.onboarding import People, materialize
from pazira_api.domain.readiness import ReadinessInput, assess
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import (
    AgendaItem,
    Contract,
    Document,
    JourneyTimer,
    NewHire,
    OnboardingTemplate,
    ProbationReview,
    Task,
)
from pazira_api.security import Principal
from pazira_api.services import settings as org
from pazira_api.services.context import Access, Ctx
from pazira_common.persian import search_key

SYSTEM = "service:pazira-journeys"


def system_ctx(base: Ctx | None = None, **kwargs: Any) -> Ctx:
    """A context acting as Pazira itself (timers, consumers, jobs) inside one organisation."""
    if base is not None:
        kwargs = {
            "session": base.session,
            "platform": base.platform,
            "settings": base.settings,
            "vault": base.vault,
            "counter": base.counter,
            "tenant_id": base.tenant_id,
            "now": base.now,
            **kwargs,
        }
    tenant = kwargs["tenant_id"]
    return Ctx(
        principal=Principal(sub=SYSTEM, scopes=frozenset(), org_id=tenant),
        access=Access(frozenset({"pazira_people_ops"})),
        **kwargs,
    )


async def get_hire(ctx: Ctx, new_hire_id: str, *, for_update: bool = False) -> NewHire:
    stmt = select(NewHire).where(NewHire.id == new_hire_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = (await ctx.session.scalars(stmt)).first()
    if row is None:
        raise Problem(404, "not-found", "Not found")
    return row


def can_see_hire(ctx: Ctx, hire: NewHire) -> bool:
    """HR and the named sensitive readers see everyone; a manager their team; a buddy their
    buddy (limited fields elsewhere)."""
    if ctx.access.hr or ctx.access.sensitive:
        return True
    return ctx.actor in {hire.manager_user_id, hire.buddy_user_id}


def ensure_can_see(ctx: Ctx, hire: NewHire) -> None:
    if not can_see_hire(ctx, hire):
        raise Problem(404, "not-found", "Not found")


def set_status(hire: NewHire, target: str, now: datetime) -> None:
    ensure("new_hire", hire.status, target)
    hire.status = target
    hire.version += 1
    stamp = {
        "invited": "invited_at",
        "offer_accepted": "offer_accepted_at",
        "contract_signed": "contract_signed_at",
        "onboarding": "started_at",
    }.get(target)
    if stamp and getattr(hire, stamp) is None:
        setattr(hire, stamp, now)


# --- onboarding templates and tasks --------------------------------------------------------------


async def pick_template(
    ctx: Ctx, hire: NewHire, template_id: str | None
) -> OnboardingTemplate | None:
    from pazira_api.services.onboarding import ensure_default_template

    if template_id:
        chosen = await ctx.session.get(OnboardingTemplate, template_id)
        if chosen is None or chosen.archived:
            raise DomainError("validation-error", "Unknown onboarding template", 422)
        return chosen
    templates = list(
        (
            await ctx.session.scalars(
                select(OnboardingTemplate).where(OnboardingTemplate.archived.is_(False))
            )
        ).all()
    )
    if not templates:
        return await ensure_default_template(ctx)
    best: tuple[int, OnboardingTemplate] | None = None
    for template in templates:
        rules = template.applies_to or {}
        score = 0
        matched = True
        for key, value in (
            ("departments", hire.department),
            ("workplaces", hire.workplace_id),
            ("contract_kinds", hire.employment_kind),
            ("titles", hire.position_title),
        ):
            wanted = rules.get(key) or []
            if wanted:
                if value is None or search_key(str(value)) not in {search_key(w) for w in wanted}:
                    matched = False
                    break
                score += 1
        if matched and (
            best is None or score > best[0] or (score == best[0] and template.is_default)
        ):
            best = (score, template)
    return best[1] if best else await ensure_default_template(ctx)


async def materialize_tasks(ctx: Ctx, hire: NewHire, template: OnboardingTemplate | None) -> int:
    """Create the tasks of the template (inactive until their gate opens). Idempotent."""
    calendar = await org.work_calendar(ctx.session, ctx.tenant_id)
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    people = People(
        hr=hire.created_by
        if hire.created_by and not hire.created_by.startswith("service:")
        else None,
        manager=hire.manager_user_id,
        buddy=hire.buddy_user_id,
        it=(row.employer or {}).get("it_user_id"),
        new_hire=hire.resana_user_id,
    )
    drafts = materialize(
        template.tasks if template else [],
        start_date=hire.start_date,
        people=people,
        calendar=calendar,
        insurance_due_day=row.insurance_task_due_day,
    )
    existing = {
        t.template_task_id
        for t in (
            await ctx.session.scalars(
                select(Task).where(Task.new_hire_id == hire.id, Task.status != "cancelled")
            )
        ).all()
    }
    created = 0
    for draft in drafts:
        if draft.template_task_id in existing:
            continue
        ctx.session.add(
            Task(
                id=new_id("tsk"),
                tenant_id=ctx.tenant_id,
                new_hire_id=hire.id,
                template_task_id=draft.template_task_id,
                kind=draft.kind,
                source="template",
                title_fa=draft.title_fa,
                title_en=draft.title_en,
                owner_role=draft.owner_role,
                assignee_user_id=draft.assignee_user_id,
                gate=draft.gate,
                active=False,
                due_date=draft.due_date,
                required=draft.required,
                depends_on=list(draft.depends_on),
                access_items=[{"name": name, "done": False} for name in draft.access_items],
                checklist=list(draft.extra.get("checklist", [])),
                unassigned_fallback=draft.unassigned_fallback,
                created_by=ctx.actor,
            )
        )
        created += 1
    hire.onboarding_template_id = template.id if template else None
    await ctx.session.flush()
    return created


async def activate_gate(ctx: Ctx, hire: NewHire, gates: tuple[str, ...]) -> list[Task]:
    tasks = list(
        (
            await ctx.session.scalars(
                select(Task).where(
                    Task.new_hire_id == hire.id,
                    Task.active.is_(False),
                    Task.status == "pending",
                    Task.gate.in_(gates),
                )
            )
        ).all()
    )
    for task in tasks:
        task.active = True
        if task.owner_role == "new_hire" and hire.resana_user_id:
            task.assignee_user_id = hire.resana_user_id
        task_assigned_event(ctx, task)
    await ctx.session.flush()
    return tasks


def task_assigned_event(ctx: Ctx, task: Task) -> None:
    ctx.emit(
        "pazira.task.assigned",
        task.id,
        {
            "task_id": task.id,
            "new_hire_id": task.new_hire_id,
            "tenant_id": ctx.tenant_id,
            "kind": task.kind,
            "owner_role": task.owner_role,
            "assignee_user_id": task.assignee_user_id,
            "due_at": task.due_date.isoformat() if task.due_date else None,
        },
        key=task.new_hire_id,
    )


async def cancel_open_work(ctx: Ctx, hire: NewHire) -> None:
    await ctx.session.execute(
        update(Task)
        .where(Task.new_hire_id == hire.id, Task.status == "pending")
        .values(status="cancelled")
    )
    await ctx.session.execute(
        update(JourneyTimer)
        .where(JourneyTimer.new_hire_id == hire.id, JourneyTimer.status == "scheduled")
        .values(status="cancelled")
    )


async def check_onboarding_complete(ctx: Ctx, hire: NewHire) -> bool:
    if hire.onboarding_completed_at is not None or hire.status in {"draft", "invited", "withdrawn"}:
        return False
    open_required = await ctx.session.scalar(
        select(func.count())
        .select_from(Task)
        .where(
            Task.new_hire_id == hire.id,
            Task.required.is_(True),
            Task.status == "pending",
        )
    )
    total_required = await ctx.session.scalar(
        select(func.count())
        .select_from(Task)
        .where(Task.new_hire_id == hire.id, Task.required.is_(True), Task.status != "cancelled")
    )
    if open_required or not total_required:
        return False
    on_time = await ctx.session.scalar(
        select(func.count())
        .select_from(Task)
        .where(
            Task.new_hire_id == hire.id,
            Task.required.is_(True),
            Task.status.in_(("done", "skipped")),
            func.date(func.timezone(TEHRAN.key, Task.completed_at)) <= Task.due_date,
        )
    )
    hire.onboarding_completed_at = ctx.now
    hire.version += 1
    accepted = hire.offer_accepted_at or hire.contract_signed_at or hire.created_at
    ctx.emit(
        "pazira.onboarding.completed",
        hire.id,
        {
            "new_hire_id": hire.id,
            "tenant_id": ctx.tenant_id,
            "source_ref": hire.source_ref,
            "completed_at": ctx.now.isoformat(),
            "required_tasks": int(total_required or 0),
            "on_time_ratio": round(int(on_time or 0) / int(total_required), 2),
            "days_accept_to_ready": max(0, (ctx.now - accepted).days) if accepted else None,
        },
        key=hire.id,
    )
    await advance_status(ctx, hire)
    return True


async def advance_status(ctx: Ctx, hire: NewHire) -> None:
    """Time- and completion-based moves: preboarding → onboarding → probation/confirmed."""
    today = tehran_today(ctx.now)
    if hire.status == "contract_signed":
        set_status(hire, "preboarding" if hire.start_date > today else "onboarding", ctx.now)
    if hire.status == "preboarding" and hire.start_date <= today:
        set_status(hire, "onboarding", ctx.now)
    if hire.status == "onboarding" and hire.onboarding_completed_at is not None:
        if hire.probation_end_date is not None and hire.probation_ended_at is None:
            set_status(hire, "probation", ctx.now)
        elif hire.probation_end_date is None:
            set_status(hire, "confirmed", ctx.now)
    await ctx.session.flush()


# --- readiness -----------------------------------------------------------------------------------


async def refresh_readiness(ctx: Ctx, hire: NewHire) -> None:
    today = tehran_today(ctx.now)
    contract_done = bool(
        await ctx.session.scalar(
            select(func.count())
            .select_from(Contract)
            .where(Contract.new_hire_id == hire.id, Contract.status == "completed")
        )
    )
    counts = dict(
        (
            await ctx.session.execute(
                select(Document.status, func.count())
                .where(Document.new_hire_id == hire.id)
                .group_by(Document.status)
            )
        ).all()
    )
    task_filter = and_(
        Task.new_hire_id == hire.id,
        Task.status == "pending",
        Task.required.is_(True),
        Task.active.is_(True),
    )
    overdue = await ctx.session.scalar(
        select(func.count()).select_from(Task).where(task_filter, Task.due_date < today)
    )
    before_start = await ctx.session.scalar(
        select(func.count()).select_from(Task).where(task_filter, Task.due_date < hire.start_date)
    )
    published = await ctx.session.scalar(
        select(func.count())
        .select_from(AgendaItem)
        .where(AgendaItem.new_hire_id == hire.id, AgendaItem.published_at.is_not(None))
    )
    result = assess(
        ReadinessInput(
            start_date=hire.start_date,
            today=today,
            contract_completed=contract_done,
            documents_missing=int(counts.get("requested", 0)),
            documents_rejected=int(counts.get("rejected", 0)),
            documents_pending_review=int(counts.get("uploaded", 0)),
            tasks_overdue=int(overdue or 0),
            tasks_open_before_start=int(before_start or 0),
            agenda_published=bool(published),
        )
    )
    hire.readiness = result.readiness
    hire.readiness_gaps = result.gaps


# --- journey planning ----------------------------------------------------------------------------


async def journey_snapshot(ctx: Ctx, hire: NewHire) -> JourneySnapshot:
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    reminders = org.section(row, "reminders")
    probation = org.section(row, "probation")
    checkins = org.section(row, "checkins")
    tasks = (await ctx.session.scalars(select(Task).where(Task.new_hire_id == hire.id))).all()
    documents = (
        await ctx.session.scalars(select(Document).where(Document.new_hire_id == hire.id))
    ).all()
    decided = bool(
        await ctx.session.scalar(
            select(func.count())
            .select_from(ProbationReview)
            .where(ProbationReview.new_hire_id == hire.id, ProbationReview.decided_at.is_not(None))
        )
    )
    return JourneySnapshot(
        new_hire_id=hire.id,
        status=hire.status,
        start_date=hire.start_date,
        probation_end_date=hire.probation_end_date,
        probation_decided=decided or hire.probation_ended_at is not None,
        tasks=[TaskSnapshot(t.id, t.status, t.due_date, t.required, t.active) for t in tasks],
        documents=[DocumentSnapshot(d.id, d.status, d.requested_at) for d in documents],
        checkin_days=tuple(int(d) for d in checkins["schedule"]),
        probation_alert_days=tuple(int(d) for d in probation["alert_days"]),
        task_reminder_offsets=tuple(int(d) for d in reminders["task_offsets"]),
        escalate_after_days=int(reminders["escalate_after_days"]),
        doc_reminder_days=tuple(int(d) for d in reminders["doc_reminder_days"]),
    )


async def replan(
    ctx: Ctx,
    hire: NewHire,
    *,
    moved_tasks: frozenset[str] = frozenset(),
    moved_checkins: frozenset[str] = frozenset(),
) -> int:
    """Bring the durable timers in line with the new hire's current state (idempotent)."""
    if hire.status == "draft" and hire.needs_review:
        return 0
    calendar = await org.work_calendar(ctx.session, ctx.tenant_id)
    desired = plan(await journey_snapshot(ctx, hire), calendar)
    keys = {t.key for t in desired}
    await ctx.session.execute(
        update(JourneyTimer)
        .where(
            JourneyTimer.new_hire_id == hire.id,
            JourneyTimer.status == "scheduled",
            JourneyTimer.key.not_in(keys) if keys else JourneyTimer.key.is_not(None),
        )
        .values(status="cancelled")
    )
    if desired:
        stmt = insert(JourneyTimer).values(
            [
                {
                    "id": new_id("tmr"),
                    "tenant_id": ctx.tenant_id,
                    "new_hire_id": hire.id,
                    "key": timer.key,
                    "kind": timer.kind,
                    "due_at": timer.due_at,
                    "payload": timer.payload,
                    "status": "scheduled",
                }
                for timer in desired
            ]
        )
        await ctx.session.execute(
            stmt.on_conflict_do_update(
                index_elements=["key"],
                set_={
                    "status": "scheduled",
                    "due_at": stmt.excluded.due_at,
                    "payload": stmt.excluded.payload,
                },
                where=and_(
                    JourneyTimer.tenant_id == ctx.tenant_id,
                    JourneyTimer.new_hire_id == hire.id,
                    (JourneyTimer.status == "cancelled")
                    | (
                        (JourneyTimer.status == "scheduled")
                        # Other timers can be waiting on a delivery retry. Preserve that backoff.
                        & (
                            JourneyTimer.key.in_(moved_checkins)
                            | (
                                JourneyTimer.payload["task_id"].astext.in_(moved_tasks)
                                & (JourneyTimer.due_at != stmt.excluded.due_at)
                            )
                        )
                    ),
                ),
            )
        )
    await ctx.session.flush()
    return len(desired)


def today_of(ctx: Ctx) -> date:
    return tehran_today(ctx.now)


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value)
