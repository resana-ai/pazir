"""Onboarding templates, tasks (mine, a new hire's, bulk, ad-hoc, ICS feed), equipment, the
first-week agenda and the team page (product doc §3 "چک‌لیست تیم‌ها و تسک‌ها" onwards)."""

import re
import secrets
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import Select, func, or_, select, text
from sqlalchemy import update as sa_update

from pazira_api.catalog import DEFAULT_AGENDA, DEFAULT_ONBOARDING_TASKS
from pazira_api.db import SessionMaker, set_tenant
from pazira_api.domain.calendar import TEHRAN, WorkCalendar, at_tehran
from pazira_api.domain.lifecycle import DomainError, not_null
from pazira_api.domain.onboarding import FIXED_KINDS, GATES, OWNER_ROLES, People, materialize
from pazira_api.errors import Problem
from pazira_api.ics import IcsEvent, calendar
from pazira_api.ids import new_id
from pazira_api.models import (
    AgendaItem,
    Contract,
    EquipmentItem,
    IcsFeed,
    NewHire,
    OnboardingTemplate,
    OrgSettings,
    Task,
    TeamIntro,
)
from pazira_api.services import lifecycle, notify, outside
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx
from pazira_common.crypto import token_hash

TASK_KINDS = ("generic", "equipment", "account_access", "document", "meeting", "follow_up")
EQUIPMENT_KINDS = ("laptop", "phone", "sim_card", "access_card", "uniform", "other")
EQUIPMENT_STATUS = ("planned", "ready", "handed_over")
TASK_ID = re.compile(r"^[a-z0-9_]{1,40}$")
MAX_TEAM = 12
DEFAULT_TEMPLATE_NAME = "قالب عمومی"


# --- who may act on a new hire -------------------------------------------------------------------


def is_manager(ctx: Ctx, hire: NewHire) -> bool:
    return hire.manager_user_id == ctx.actor


async def is_assignee_of(ctx: Ctx, hire_id: str) -> bool:
    return bool(
        await ctx.session.scalar(
            select(func.count())
            .select_from(Task)
            .where(Task.new_hire_id == hire_id, Task.assignee_user_id == ctx.actor)
        )
    )


def require_hr_or_manager(ctx: Ctx, hire: NewHire) -> None:
    if not (ctx.access.hr or is_manager(ctx, hire)):
        raise Problem(403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"])


async def require_team_member(ctx: Ctx, hire: NewHire) -> None:
    """HR, the manager, the buddy or someone with a task for this person (IT…)."""
    if ctx.access.hr or ctx.actor in {hire.manager_user_id, hire.buddy_user_id}:
        return
    if not await is_assignee_of(ctx, hire.id):
        raise Problem(404, "not-found", "Not found")


# --- onboarding templates ------------------------------------------------------------------------


def normalize_tasks(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate the tasks of a template: unique ids, known roles and gates, acyclic dependencies."""
    clean: list[dict[str, Any]] = []
    ids: set[str] = set()
    for raw in items:
        task_id = str(raw.get("id") or "").strip()
        if not TASK_ID.match(task_id) or task_id in ids:
            raise DomainError(
                "validation-error", "Task ids must be unique slugs", 422, task_id=task_id
            )
        title = str(raw.get("title_fa") or "").strip()
        if not title or len(title) > 300:
            raise DomainError("validation-error", "Every task needs a title", 422, task_id=task_id)
        role = str(raw.get("owner_role", "hr"))
        gate = str(raw.get("gate", "contract_signed"))
        kind = str(raw.get("kind", "generic"))
        if role not in OWNER_ROLES or gate not in GATES or kind not in TASK_KINDS:
            raise DomainError(
                "validation-error", "Unknown role, gate or kind", 422, task_id=task_id
            )
        offset = int(raw.get("offset_days", 0))
        if not -60 <= offset <= 120:
            raise DomainError(
                "validation-error", "Offsets are -60 to 120 working days", 422, task_id=task_id
            )
        access = [str(a).strip()[:80] for a in raw.get("access_items", []) if str(a).strip()]
        ids.add(task_id)
        clean.append(
            {
                "id": task_id,
                "title_fa": title,
                "title_en": str(raw.get("title_en") or title)[:300],
                "kind": kind,
                "owner_role": role,
                "gate": gate,
                "offset_days": offset,
                "required": bool(raw.get("required", True)),
                "depends_on": [str(d) for d in raw.get("depends_on", [])],
                "access_items": access[:20],
            }
        )
    graph = {t["id"]: t["depends_on"] for t in clean}
    for task_id, deps in graph.items():
        for dep in deps:
            if dep not in graph or dep == task_id:
                raise DomainError("validation-error", "Unknown dependency", 422, task_id=task_id)
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(node: str) -> None:
        if node in done:
            return
        if node in visiting:
            raise DomainError(
                "validation-error", "Task dependencies form a cycle", 422, task_id=node
            )
        visiting.add(node)
        for dep in graph[node]:
            visit(dep)
        visiting.discard(node)
        done.add(node)

    for node in graph:
        visit(node)
    return clean


def _applies_to(raw: dict[str, Any] | None) -> dict[str, list[str]]:
    raw = raw or {}
    return {
        key: [str(v) for v in raw.get(key, [])][:50]
        for key in ("departments", "workplaces", "contract_kinds", "titles")
    }


async def ensure_default_template(ctx: Ctx) -> OnboardingTemplate:
    """The organisation's general template, created from Pazira's defaults on first use."""
    existing = (
        await ctx.session.scalars(
            select(OnboardingTemplate).where(
                OnboardingTemplate.is_default.is_(True), OnboardingTemplate.archived.is_(False)
            )
        )
    ).first()
    if existing is not None:
        return existing
    template = OnboardingTemplate(
        id=new_id("otpl"),
        tenant_id=ctx.tenant_id,
        name=DEFAULT_TEMPLATE_NAME,
        applies_to=_applies_to(None),
        is_default=True,
        tasks=normalize_tasks([dict(t) for t in DEFAULT_ONBOARDING_TASKS]),
        created_by=ctx.actor,
    )
    ctx.session.add(template)
    await ctx.session.flush()
    return template


async def list_templates(ctx: Ctx) -> list[OnboardingTemplate]:
    await ensure_default_template(ctx)
    return list(
        (
            await ctx.session.scalars(
                select(OnboardingTemplate)
                .where(OnboardingTemplate.archived.is_(False))
                .order_by(OnboardingTemplate.is_default.desc(), OnboardingTemplate.name)
            )
        ).all()
    )


async def get_template(
    ctx: Ctx, template_id: str, *, for_update: bool = False
) -> OnboardingTemplate:
    stmt = select(OnboardingTemplate).where(
        OnboardingTemplate.id == template_id, OnboardingTemplate.archived.is_(False)
    )
    if for_update:
        stmt = stmt.with_for_update()
    row = (await ctx.session.scalars(stmt)).first()
    if row is None:
        raise Problem(404, "not-found", "Not found")
    return row


async def preview_plan(ctx: Ctx, template_id: str, start_date: date) -> dict[str, Any]:
    """Resolve a tenant's active template without creating settings, hires or tasks."""
    ctx.require_hr()
    template = await get_template(ctx, template_id)
    row = await ctx.session.get(OrgSettings, ctx.tenant_id)
    if row is None:
        calendar = WorkCalendar.of(h.day for h in await org.org_holidays(ctx.session))
    else:
        calendar = await org.work_calendar(ctx.session, ctx.tenant_id)
    tasks = preview_schedule(
        template.tasks,
        start_date=start_date,
        calendar=calendar,
        insurance_due_day=row.insurance_task_due_day if row else None,
    )
    return {
        "onboarding_template_id": template.id,
        "template_version": template.version,
        "start_date": start_date.isoformat(),
        "tasks": tasks,
        "count": len(tasks),
        "required_count": sum(task["required"] for task in tasks),
    }


def preview_schedule(
    tasks: list[dict[str, Any]],
    *,
    start_date: date,
    calendar: WorkCalendar,
    insurance_due_day: int | None,
) -> list[dict[str, Any]]:
    """Use the live task planner, returning only fields needed to review a timetable."""
    drafts = materialize(
        tasks,
        start_date=start_date,
        people=People(hr=None),
        calendar=calendar,
        insurance_due_day=insurance_due_day,
    )
    return [
        {
            "template_task_id": task.template_task_id,
            "title_fa": task.title_fa,
            "title_en": task.title_en,
            "kind": task.kind,
            "owner_role": task.owner_role,
            "gate": task.gate,
            "due_date": task.due_date.isoformat(),
            "required": task.required,
            "depends_on": list(task.depends_on),
        }
        for task in sorted(drafts, key=lambda item: item.due_date)
    ]


async def _clear_default(ctx: Ctx, keep: str) -> None:
    await ctx.session.execute(
        sa_update(OnboardingTemplate)
        .where(OnboardingTemplate.id != keep, OnboardingTemplate.is_default.is_(True))
        .values(is_default=False)
    )


async def create_template(ctx: Ctx, data: dict[str, Any]) -> OnboardingTemplate:
    ctx.require_hr()
    template = OnboardingTemplate(
        id=new_id("otpl"),
        tenant_id=ctx.tenant_id,
        name=str(data["name"]).strip()[:200],
        applies_to=_applies_to(data.get("applies_to")),
        is_default=bool(data.get("is_default", False)),
        tasks=normalize_tasks(list(data.get("tasks", []))),
        created_by=ctx.actor,
    )
    ctx.session.add(template)
    await ctx.session.flush()
    if template.is_default:
        await _clear_default(ctx, template.id)
    ctx.audit("onboarding_template.create", template.id)
    return template


async def update_template(
    ctx: Ctx, template: OnboardingTemplate, patch: dict[str, Any]
) -> OnboardingTemplate:
    """Changes apply to new hires from now on; existing tasks never change behind anyone's back."""
    ctx.require_hr()
    not_null(patch, "name", "tasks")
    if "name" in patch:
        template.name = str(patch["name"]).strip()[:200]
    if "applies_to" in patch:
        template.applies_to = _applies_to(patch["applies_to"])
    if "tasks" in patch:
        template.tasks = normalize_tasks(list(patch["tasks"]))
    if patch.get("is_default"):
        template.is_default = True
        await _clear_default(ctx, template.id)
    template.version += 1
    await ctx.session.flush()
    ctx.audit("onboarding_template.update", template.id)
    return template


async def delete_template(ctx: Ctx, template: OnboardingTemplate) -> None:
    ctx.require_hr()
    used = await ctx.session.scalar(
        select(func.count())
        .select_from(NewHire)
        .where(NewHire.onboarding_template_id == template.id)
    )
    if used or template.is_default:
        raise DomainError("conflict", "The template is in use or is the default", 409)
    template.archived = True
    template.version += 1
    ctx.audit("onboarding_template.delete", template.id)


async def duplicate_template(
    ctx: Ctx, template: OnboardingTemplate, name: str | None
) -> OnboardingTemplate:
    return await create_template(
        ctx,
        {
            "name": name or f"{template.name} (رونوشت)",
            "applies_to": template.applies_to,
            "tasks": template.tasks,
        },
    )


async def open_gates(ctx: Ctx, hire: NewHire) -> tuple[str, ...]:
    """Gates already passed. Without an offer in Pazira (it was accepted in Kadr, Niroo, Fori…)
    sending the contract opens the ``offer_accepted`` gate."""
    if hire.contract_signed_at is not None:
        return ("offer_accepted", "contract_signed")
    if hire.offer_accepted_at is not None:
        return ("offer_accepted",)
    sent = await ctx.session.scalar(
        select(func.count())
        .select_from(Contract)
        .where(
            Contract.new_hire_id == hire.id,
            Contract.status.in_(("sent", "employee_signed", "completed")),
        )
    )
    return ("offer_accepted",) if sent else ()


async def apply_template(
    ctx: Ctx, hire: NewHire, template_id: str, *, dry_run: bool
) -> dict[str, Any]:
    """Apply or swap the template; the preview lists the tasks added, kept and cancelled."""
    ctx.require_hr()
    if hire.status in {"withdrawn", "confirmed", "not_confirmed", "left"}:
        raise DomainError("invalid-transition", "This new hire is closed", 409)
    template = await get_template(ctx, template_id)
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    drafts = materialize(
        template.tasks,
        start_date=hire.start_date,
        people=People(
            hr=hire.created_by,
            manager=hire.manager_user_id,
            buddy=hire.buddy_user_id,
            it=(row.employer or {}).get("it_user_id"),
            new_hire=hire.resana_user_id,
        ),
        calendar=await org.work_calendar(ctx.session, ctx.tenant_id),
        insurance_due_day=row.insurance_task_due_day,
    )
    wanted = {d.template_task_id: d for d in drafts}
    current = (
        await ctx.session.scalars(
            select(Task).where(
                Task.new_hire_id == hire.id,
                Task.status != "cancelled",
                Task.template_task_id.is_not(None),
            )
        )
    ).all()
    have = {t.template_task_id: t for t in current}
    removed = [t for t in current if t.template_task_id not in wanted and t.status == "pending"]
    preview = {
        "template_id": template.id,
        "add": [
            {"template_task_id": k, "title_fa": d.title_fa, "due_date": d.due_date.isoformat()}
            for k, d in wanted.items()
            if k not in have
        ],
        "keep": [{"task_id": t.id, "title_fa": t.title_fa} for k, t in have.items() if k in wanted],
        "cancel": [{"task_id": t.id, "title_fa": t.title_fa} for t in removed],
    }
    if dry_run:
        return preview
    for task in removed:
        task.status = "cancelled"
        task.version += 1
    await lifecycle.materialize_tasks(ctx, hire, template)
    gates = await open_gates(ctx, hire)
    if gates:
        await lifecycle.activate_gate(ctx, hire, gates)
    hire.version += 1
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    ctx.audit("new_hire.apply_template", hire.id, template_id=template.id)
    return preview


# --- tasks ---------------------------------------------------------------------------------------


def task_query(ctx: Ctx, filters: dict[str, Any]) -> Select[Task]:
    stmt = select(Task).where(Task.status != "cancelled")
    if not ctx.access.hr:
        managed = select(NewHire.id).where(NewHire.manager_user_id == ctx.actor)
        stmt = stmt.where(
            or_(
                (Task.assignee_user_id == ctx.actor) & Task.active.is_(True),
                Task.new_hire_id.in_(managed),
            )
        )
    assignee = filters.get("assignee")
    if assignee == "me" or filters.get("mine"):
        stmt = stmt.where(Task.assignee_user_id == ctx.actor, Task.active.is_(True))
    elif assignee:
        stmt = stmt.where(Task.assignee_user_id == assignee)
    if filters.get("new_hire_id"):
        stmt = stmt.where(Task.new_hire_id == filters["new_hire_id"])
    today = lifecycle.today_of(ctx)
    statuses = set(filters.get("status") or [])
    if statuses:
        conditions = []
        for status in statuses:
            if status == "overdue":
                conditions.append((Task.status == "pending") & (Task.due_date < today))
            else:
                conditions.append(Task.status == status)
        stmt = stmt.where(or_(*conditions))
    if filters.get("due_within_days") is not None:
        stmt = stmt.where(
            Task.status == "pending",
            Task.due_date <= today + timedelta(days=int(filters["due_within_days"])),
        )
    if filters.get("owner_role"):
        stmt = stmt.where(Task.owner_role == filters["owner_role"])
    return stmt


async def hires_by_id(ctx: Ctx, ids: set[str]) -> dict[str, NewHire]:
    if not ids:
        return {}
    rows = (await ctx.session.scalars(select(NewHire).where(NewHire.id.in_(ids)))).all()
    return {h.id: h for h in rows}


async def get_task(ctx: Ctx, task_id: str, *, for_update: bool = False) -> tuple[Task, NewHire]:
    stmt = select(Task).where(Task.id == task_id, Task.status != "cancelled")
    if for_update:
        stmt = stmt.with_for_update()
    task = (await ctx.session.scalars(stmt)).first()
    if task is None:
        raise Problem(404, "not-found", "Not found")
    hire = await lifecycle.get_hire(ctx, task.new_hire_id)
    if not (ctx.access.hr or is_manager(ctx, hire) or task.assignee_user_id == ctx.actor):
        raise Problem(404, "not-found", "Not found")
    return task, hire


def _role_on(ctx: Ctx, task: Task, hire: NewHire) -> str:
    if ctx.access.hr:
        return "hr"
    if is_manager(ctx, hire):
        return "manager"
    return "assignee"


async def _check_dependencies(ctx: Ctx, task: Task) -> None:
    if not task.depends_on:
        return
    finished = set(
        (
            await ctx.session.scalars(
                select(Task.template_task_id).where(
                    Task.new_hire_id == task.new_hire_id,
                    Task.template_task_id.in_(task.depends_on),
                    Task.status.in_(("done", "skipped")),
                )
            )
        ).all()
    )
    missing = [d for d in task.depends_on if d not in finished]
    if missing:
        raise DomainError(
            "dependency-not-done", "Tasks this one depends on are not done", 409, depends_on=missing
        )


async def notify_assignee(ctx: Ctx, task: Task, hire: NewHire) -> None:
    if not task.assignee_user_id or task.assignee_user_id == ctx.actor:
        return
    await notify.send(
        ctx.platform,
        template="task_assigned",
        org_id=ctx.tenant_id,
        user_id=task.assignee_user_id,
        channels=["in_app", "email", "bale"],
        data={
            "task_title": task.title_fa,
            "new_hire_name": hire.name_fa,
            "position_title": hire.position_title,
            "due_date": task.due_date.isoformat() if task.due_date else None,
            "link": f"{str(ctx.settings.web_url).rstrip('/')}/tasks/{task.id}",
        },
        key=f"task-assigned:{task.id}:{task.assignee_user_id}",
    )


async def update_task(ctx: Ctx, task: Task, hire: NewHire, patch: dict[str, Any]) -> Task:
    role = _role_on(ctx, task, hire)
    fixed = task.kind in FIXED_KINDS
    if fixed and role != "hr":
        raise Problem(
            403, "forbidden", "Only HR closes this task", required_relation=["pazira_people_ops"]
        )
    if ("assignee_user_id" in patch or "due_date" in patch) and role == "assignee":
        raise Problem(403, "forbidden", "Only HR or the manager reassigns")
    if "assignee_user_id" in patch and patch["assignee_user_id"] != task.assignee_user_id:
        members = {m.user_id for m in await ctx.platform.org_members(ctx.tenant_id)}
        new_assignee = patch["assignee_user_id"]
        if new_assignee not in members and new_assignee != hire.resana_user_id:
            raise DomainError(
                "validation-error",
                "Not a member of the organisation",
                422,
                field="assignee_user_id",
            )
        task.assignee_user_id = new_assignee
        task.unassigned_fallback = False
        task.escalation_level = 0
        if task.active:
            lifecycle.task_assigned_event(ctx, task)
            await notify_assignee(ctx, task, hire)
    moved = False
    if "due_date" in patch:
        value = patch["due_date"]  # null clears it, like the notes
        revised = date.fromisoformat(value) if isinstance(value, str) else value
        if revised != task.due_date:
            task.due_date = revised
            if task.source == "template":
                task.due_date_fixed = True
            task.escalation_level = 0
            moved = True
    if "notes" in patch:
        task.notes = str(patch["notes"] or "")[:2000] or None
    if patch.get("access_items") is not None:
        ticks = {str(i["name"]): bool(i.get("done")) for i in patch["access_items"]}
        task.access_items = [
            {"name": item["name"], "done": ticks.get(item["name"], bool(item.get("done")))}
            for item in task.access_items
        ]
    status = patch.get("status")
    if status and status != task.status:
        await _change_status(ctx, task, hire, role, status, patch.get("skip_reason"))
    task.version += 1
    await ctx.session.flush()
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire, moved_tasks=frozenset({task.id}) if moved else frozenset())
    ctx.audit("task.update", task.id, fields=sorted(patch), new_hire_id=hire.id)
    return task


async def _change_status(
    ctx: Ctx, task: Task, hire: NewHire, role: str, status: str, reason: str | None
) -> None:
    if status == "done":
        if not task.active:
            raise DomainError(
                "invalid-transition", "This task opens at its gate", 409, gate=task.gate
            )
        await _check_dependencies(ctx, task)
        task.status, task.completed_by, task.completed_at = "done", ctx.actor, ctx.now
        task.skip_reason = None
        await lifecycle.check_onboarding_complete(ctx, hire)
    elif status == "skipped":
        if (task.required or task.kind in FIXED_KINDS) and role != "hr":
            raise Problem(403, "forbidden", "Only HR skips a required task")
        if (task.required or task.kind in FIXED_KINDS) and not (reason or "").strip():
            raise DomainError("reason-required", "A reason is required", 422)
        task.status, task.completed_by, task.completed_at = "skipped", ctx.actor, ctx.now
        task.skip_reason = (reason or "").strip()[:500] or None
        await lifecycle.check_onboarding_complete(ctx, hire)
    elif status == "pending":
        if role == "assignee" and task.completed_by not in {ctx.actor, None}:
            raise Problem(403, "forbidden", "Only HR or the person who closed it reopens it")
        task.status, task.completed_by, task.completed_at = "pending", None, None
        task.skip_reason = None
    else:
        raise DomainError("validation-error", "Unknown task status", 422)


async def complete_task(
    ctx: Ctx, task_id: str, note: str | None, access_items_done: list[str] | None
) -> Task:
    """The MCP ``complete_onboarding_task``: only the person the task is assigned to."""
    task, hire = await get_task(ctx, task_id, for_update=True)
    if task.assignee_user_id != ctx.actor:
        raise Problem(403, "forbidden", "Only the assignee completes this task")
    patch: dict[str, Any] = {"status": "done"}
    if note:
        patch["notes"] = note[:500]
    if access_items_done:
        patch["access_items"] = [{"name": n, "done": True} for n in access_items_done]
    return await update_task(ctx, task, hire, patch)


async def bulk_tasks(
    ctx: Ctx, task_ids: list[str], action: str, assignee_user_id: str | None
) -> list[dict[str, Any]]:
    """Each task in its own savepoint, so one refusal does not undo the rest."""
    if action not in {"done", "assign"}:
        raise DomainError("validation-error", "Unknown action", 422)
    patch: dict[str, Any] = (
        {"status": "done"} if action == "done" else {"assignee_user_id": assignee_user_id}
    )
    results: list[dict[str, Any]] = []
    for task_id in dict.fromkeys(task_ids):
        try:
            async with ctx.session.begin_nested():
                task, hire = await get_task(ctx, task_id, for_update=True)
                await update_task(ctx, task, hire, dict(patch))
            results.append({"task_id": task_id, "ok": True})
        except (DomainError, Problem) as exc:
            results.append({"task_id": task_id, "ok": False, "error": exc.slug})
    return results


async def create_task(ctx: Ctx, hire: NewHire, data: dict[str, Any]) -> Task:
    require_hr_or_manager(ctx, hire)
    if hire.status in {"withdrawn", "confirmed", "not_confirmed", "left"}:
        raise DomainError("invalid-transition", "This new hire is closed", 409)
    role = str(data.get("owner_role", "hr"))
    if role not in OWNER_ROLES:
        raise DomainError("validation-error", "Unknown owner role", 422, field="owner_role")
    assignee = data.get("assignee_user_id") or {
        "manager": hire.manager_user_id,
        "buddy": hire.buddy_user_id,
        "new_hire": hire.resana_user_id,
    }.get(role)
    members = {m.user_id for m in await ctx.platform.org_members(ctx.tenant_id)}
    if assignee and assignee not in members and assignee != hire.resana_user_id:
        raise DomainError(
            "validation-error", "Not a member of the organisation", 422, field="assignee_user_id"
        )
    due = data.get("due_date")
    title = str(data["title_fa"]).strip()[:300]
    task = Task(
        id=new_id("tsk"),
        tenant_id=ctx.tenant_id,
        new_hire_id=hire.id,
        template_task_id=None,
        kind="follow_up" if data.get("origin_checkin_id") else str(data.get("kind", "generic")),
        source="check_in" if data.get("origin_checkin_id") else "ad_hoc",
        title_fa=title,
        title_en=str(data.get("title_en") or title)[:300],
        notes=(str(data.get("notes") or "")[:2000]) or None,
        owner_role=role,
        assignee_user_id=assignee or ctx.actor,
        gate="none",
        active=True,
        due_date=due if isinstance(due, date) or due is None else date.fromisoformat(str(due)),
        required=bool(data.get("required", False)),
        unassigned_fallback=assignee is None,
        origin_checkin_id=data.get("origin_checkin_id"),
        created_by=ctx.actor,
    )
    ctx.session.add(task)
    await ctx.session.flush()
    lifecycle.task_assigned_event(ctx, task)
    await notify_assignee(ctx, task, hire)
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    ctx.audit("task.create", task.id, new_hire_id=hire.id)
    return task


# --- personal ICS feed of due dates --------------------------------------------------------------


async def create_feed(ctx: Ctx) -> str:
    """A new private feed URL; the previous one stops working."""
    await revoke_feed(ctx)
    token = secrets.token_urlsafe(24)
    ctx.session.add(
        IcsFeed(
            id=new_id("ics"),
            tenant_id=ctx.tenant_id,
            user_id=ctx.actor,
            token_hash=token_hash(token),
        )
    )
    await ctx.session.flush()
    ctx.audit("tasks.feed_created", f"user:{ctx.actor}")
    return f"{str(ctx.settings.public_url).rstrip('/')}/v1/tasks/feed.ics?token={token}"


async def revoke_feed(ctx: Ctx) -> None:
    await ctx.session.execute(
        sa_update(IcsFeed)
        .where(IcsFeed.user_id == ctx.actor, IcsFeed.revoked_at.is_(None))
        .values(revoked_at=ctx.now)
    )


async def feed_ics(sessionmaker: SessionMaker, token: str, web_url: str, now: datetime) -> str:
    """Resolve the token across organisations (it carries no org), then read inside that org."""
    async with sessionmaker() as session, session.begin():
        await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
        feed = (
            await session.scalars(
                select(IcsFeed).where(
                    IcsFeed.token_hash == token_hash(token), IcsFeed.revoked_at.is_(None)
                )
            )
        ).first()
        await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
        if feed is None:
            raise Problem(404, "not-found", "Not found")
        await set_tenant(session, feed.tenant_id)
        rows = (
            await session.execute(
                select(Task, NewHire.name_fa)
                .join(NewHire, NewHire.id == Task.new_hire_id)
                .where(
                    Task.assignee_user_id == feed.user_id,
                    Task.active.is_(True),
                    Task.status == "pending",
                    Task.due_date.is_not(None),
                )
                .order_by(Task.due_date)
                .limit(500)
            )
        ).all()
    events = [
        IcsEvent(
            uid=f"{task.id}@pazira.resana.ai",
            summary=f"{task.title_fa} — {name}",
            start=task.due_date,
            url=f"{web_url.rstrip('/')}/tasks/{task.id}",
        )
        for task, name in rows
        if task.due_date is not None
    ]
    return calendar("Pazira", events, now)


# --- equipment -----------------------------------------------------------------------------------


async def list_equipment(ctx: Ctx, hire: NewHire) -> list[EquipmentItem]:
    await require_team_member(ctx, hire)
    return list(
        (
            await ctx.session.scalars(
                select(EquipmentItem)
                .where(EquipmentItem.new_hire_id == hire.id)
                .order_by(EquipmentItem.created_at)
            )
        ).all()
    )


async def _require_equipment_editor(ctx: Ctx, hire: NewHire) -> None:
    if not (ctx.access.hr or await is_assignee_of(ctx, hire.id)):
        raise Problem(403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"])


async def create_equipment(ctx: Ctx, hire: NewHire, data: dict[str, Any]) -> EquipmentItem:
    await _require_equipment_editor(ctx, hire)
    kind = str(data.get("kind", "other"))
    if kind not in EQUIPMENT_KINDS:
        raise DomainError("validation-error", "Unknown equipment kind", 422, field="kind")
    item = EquipmentItem(
        id=new_id("eqp"),
        tenant_id=ctx.tenant_id,
        new_hire_id=hire.id,
        kind=kind,
        description=str(data["description"]).strip()[:300],
        serial_no=(str(data.get("serial_no") or "").strip()[:120]) or None,
        high_value=bool(data.get("high_value", kind in {"laptop", "phone"})),
        status="planned",
    )
    ctx.session.add(item)
    await ctx.session.flush()
    ctx.audit("equipment.create", item.id, new_hire_id=hire.id)
    return item


async def get_equipment(ctx: Ctx, item_id: str) -> tuple[EquipmentItem, NewHire]:
    item = (
        await ctx.session.scalars(
            select(EquipmentItem).where(EquipmentItem.id == item_id).with_for_update()
        )
    ).first()
    if item is None:
        raise Problem(404, "not-found", "Not found")
    hire = await lifecycle.get_hire(ctx, item.new_hire_id)
    await require_team_member(ctx, hire)
    return item, hire


async def update_equipment(
    ctx: Ctx, item: EquipmentItem, hire: NewHire, patch: dict[str, Any]
) -> EquipmentItem:
    await _require_equipment_editor(ctx, hire)
    if item.acknowledged_at is not None:
        raise DomainError("invalid-transition", "The new hire already acknowledged this item", 409)
    not_null(patch, "description", "high_value")
    for attr in ("description", "serial_no", "high_value"):
        if attr in patch:
            setattr(item, attr, patch[attr])
    status = patch.get("status")
    if status and status != item.status:
        if status not in EQUIPMENT_STATUS:
            raise DomainError("validation-error", "Unknown status", 422, field="status")
        item.status = status
        if status == "handed_over":
            item.handed_over_by, item.handed_over_at = ctx.actor, ctx.now
            if hire.resana_user_id:
                await notify.send(
                    ctx.platform,
                    template="equipment_handed_over",
                    org_id=ctx.tenant_id,
                    user_id=hire.resana_user_id,
                    locale=hire.language,
                    channels=["in_app", "sms"],
                    data={
                        "company": await org.company_name(ctx.session, ctx.tenant_id),
                        "link": f"{str(ctx.settings.portal_url).rstrip('/')}/equipment",
                    },
                    key=f"equipment:{item.id}:handed_over",
                )
    item.version += 1
    await ctx.session.flush()
    ctx.audit("equipment.update", item.id, status=item.status)
    return item


async def delete_equipment(ctx: Ctx, item: EquipmentItem, hire: NewHire) -> None:
    await _require_equipment_editor(ctx, hire)
    if item.status != "planned":
        raise DomainError("invalid-transition", "Only planned items can be removed", 409)
    await ctx.session.delete(item)
    ctx.audit("equipment.delete", item.id, new_hire_id=hire.id)


# --- first-week agenda ---------------------------------------------------------------------------


async def list_agenda(ctx: Ctx, hire: NewHire) -> list[AgendaItem]:
    await require_team_member(ctx, hire)
    return await agenda_items(ctx, hire.id)


async def agenda_items(ctx: Ctx, hire_id: str, *, published_only: bool = False) -> list[AgendaItem]:
    stmt = select(AgendaItem).where(AgendaItem.new_hire_id == hire_id)
    if published_only:
        stmt = stmt.where(AgendaItem.published_at.is_not(None))
    return list((await ctx.session.scalars(stmt.order_by(AgendaItem.starts_at))).all())


def _when(value: Any) -> datetime:
    moment = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=TEHRAN)
    return moment


async def create_agenda(ctx: Ctx, hire: NewHire, data: dict[str, Any]) -> list[AgendaItem]:
    """One item, or ``{"preset": "first_day"}`` for arrival, meeting the team and lunch."""
    require_hr_or_manager(ctx, hire)
    members = {m.user_id for m in await ctx.platform.org_members(ctx.tenant_id)}
    if data.get("preset") == "first_day":
        rows = [
            {
                "starts_at": at_tehran(hire.start_date, item["hour"], item["minute"]),
                "ends_at": at_tehran(hire.start_date, item["hour"], item["minute"])
                + timedelta(minutes=item["minutes"]),
                "title": item["title"],
                "with_user_ids": [
                    u
                    for u in (
                        hire.buddy_user_id if "همراه" in item["title"] else hire.manager_user_id,
                    )
                    if u
                ],
            }
            for item in DEFAULT_AGENDA
        ]
    else:
        rows = [data]
    created = []
    for row in rows:
        with_users = [str(u) for u in row.get("with_user_ids", []) if str(u) in members][:10]
        item = AgendaItem(
            id=new_id("agd"),
            tenant_id=ctx.tenant_id,
            new_hire_id=hire.id,
            starts_at=_when(row["starts_at"]),
            ends_at=_when(row["ends_at"]) if row.get("ends_at") else None,
            title=str(row["title"]).strip()[:200],
            place=(str(row.get("place") or "").strip()[:300]) or None,
            meeting_url=(str(row.get("meeting_url") or "").strip()[:500]) or None,
            with_user_ids=with_users,
        )
        if item.ends_at is not None and item.ends_at <= item.starts_at:
            raise DomainError(
                "validation-error", "The end is before the start", 422, field="ends_at"
            )
        ctx.session.add(item)
        created.append(item)
    await ctx.session.flush()
    ctx.audit("agenda.create", hire.id, items=len(created))
    return created


async def get_agenda_item(ctx: Ctx, item_id: str) -> tuple[AgendaItem, NewHire]:
    item = (
        await ctx.session.scalars(
            select(AgendaItem).where(AgendaItem.id == item_id).with_for_update()
        )
    ).first()
    if item is None:
        raise Problem(404, "not-found", "Not found")
    hire = await lifecycle.get_hire(ctx, item.new_hire_id)
    lifecycle.ensure_can_see(ctx, hire)
    return item, hire


async def update_agenda_item(
    ctx: Ctx, item: AgendaItem, hire: NewHire, patch: dict[str, Any]
) -> AgendaItem:
    require_hr_or_manager(ctx, hire)
    not_null(patch, "title", "starts_at")
    for attr in ("title", "place", "meeting_url"):
        if attr in patch:
            setattr(
                item,
                attr,
                (str(patch[attr] or "").strip() or None)
                if attr != "title"
                else str(patch[attr]).strip()[:200],
            )
    if "starts_at" in patch:
        item.starts_at = _when(patch["starts_at"])
    if "ends_at" in patch:
        item.ends_at = _when(patch["ends_at"]) if patch["ends_at"] else None
    if "with_user_ids" in patch:
        members = {m.user_id for m in await ctx.platform.org_members(ctx.tenant_id)}
        chosen = patch["with_user_ids"] or []
        item.with_user_ids = [str(u) for u in chosen if str(u) in members][:10]
    item.version += 1
    if item.published_at is not None:
        await outside.put_in_calendar(ctx, hire, [item], changed=True)
        await _announce(ctx, hire, [item], "agenda_updated")
    await ctx.session.flush()
    ctx.audit("agenda.update", item.id)
    return item


async def delete_agenda_item(ctx: Ctx, item: AgendaItem, hire: NewHire) -> None:
    require_hr_or_manager(ctx, hire)
    await outside.remove_from_calendar(ctx, item)
    await ctx.session.delete(item)
    ctx.audit("agenda.delete", item.id, new_hire_id=hire.id)


async def _announce(ctx: Ctx, hire: NewHire, items: list[AgendaItem], template: str) -> None:
    """Calendar invitations go to everyone in the items (Core ``comms`` attaches the ICS)."""
    people = {u for item in items for u in item.with_user_ids}
    for user_id in sorted(people):
        await notify.send(
            ctx.platform,
            template=template,
            org_id=ctx.tenant_id,
            user_id=user_id,
            channels=["in_app", "email"],
            data={
                "new_hire_name": hire.name_fa,
                "start_date": hire.start_date.isoformat(),
                "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}",
            },
            key=f"{template}:{hire.id}:{user_id}:{items[0].version if items else 0}",
        )


async def publish_agenda(ctx: Ctx, hire: NewHire) -> list[AgendaItem]:
    """Show the plan in the portal, invite the people in it and close the manager's plan task."""
    require_hr_or_manager(ctx, hire)
    items = await agenda_items(ctx, hire.id)
    if not items:
        raise DomainError("validation-error", "Add at least one item first", 422)
    for item in items:
        item.published_at = item.published_at or ctx.now
    await outside.put_in_calendar(ctx, hire, items)
    await _announce(ctx, hire, items, "agenda_published")
    welcomed = await outside.welcome(ctx, hire, items)
    if hire.resana_user_id:
        await notify.send(
            ctx.platform,
            template="first_week_published",
            org_id=ctx.tenant_id,
            user_id=hire.resana_user_id,
            locale=hire.language,
            channels=["in_app"] if welcomed else ["in_app", "email"],
            data={
                "company": await org.company_name(ctx.session, ctx.tenant_id),
                "start_date": hire.start_date.isoformat(),
                "link": f"{str(ctx.settings.portal_url).rstrip('/')}/first-week",
            },
            key=f"first-week:{hire.id}",
        )
    plan_task = (
        await ctx.session.scalars(
            select(Task).where(
                Task.new_hire_id == hire.id,
                Task.template_task_id == "first_week_plan",
                Task.status == "pending",
                Task.active.is_(True),
            )
        )
    ).first()
    if plan_task is not None:
        plan_task.status, plan_task.completed_by, plan_task.completed_at = (
            "done",
            ctx.actor,
            ctx.now,
        )
        plan_task.version += 1
        await lifecycle.check_onboarding_complete(ctx, hire)
    await ctx.session.flush()
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    ctx.audit("agenda.publish", hire.id, items=len(items))
    return items


def agenda_ics(hire: NewHire, items: list[AgendaItem], now: datetime) -> str:
    return calendar(
        f"هفته‌ی اول — {hire.name_fa}",
        [
            IcsEvent(
                uid=f"{item.id}@pazira.resana.ai",
                summary=item.title,
                start=item.starts_at,
                end=item.ends_at,
                location=item.place,
                url=item.meeting_url,
            )
            for item in items
        ],
        now,
    )


# --- team page -----------------------------------------------------------------------------------


async def team(ctx: Ctx, hire_id: str) -> list[TeamIntro]:
    return list(
        (
            await ctx.session.scalars(
                select(TeamIntro).where(TeamIntro.new_hire_id == hire_id).order_by(TeamIntro.id)
            )
        ).all()
    )


async def replace_team(ctx: Ctx, hire: NewHire, items: list[dict[str, Any]]) -> list[TeamIntro]:
    require_hr_or_manager(ctx, hire)
    members = {m.user_id for m in await ctx.platform.org_members(ctx.tenant_id)}
    if len(items) > MAX_TEAM:
        raise DomainError("validation-error", "At most 12 teammates", 422)
    for row in await team(ctx, hire.id):
        await ctx.session.delete(row)
    for item in items:
        user_id = str(item["user_id"])
        if user_id not in members:
            raise DomainError(
                "validation-error", "Not a member of the organisation", 422, user_id=user_id
            )
        ctx.session.add(
            TeamIntro(
                id=new_id("tmi"),
                tenant_id=ctx.tenant_id,
                new_hire_id=hire.id,
                user_id=user_id,
                role=str(item.get("role") or "")[:120],
                intro=(str(item.get("intro") or "").strip()[:300]) or None,
            )
        )
    await ctx.session.flush()
    ctx.audit("team.replace", hire.id, count=len(items))
    return await team(ctx, hire.id)
