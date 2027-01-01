"""New hires: register (manual, CSV, source products, MCP), edit, invite, withdraw, restore."""

import secrets
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy import update as sa_update

from pazira_api.db import one_at_a_time
from pazira_api.domain.calendar import TEHRAN
from pazira_api.domain.importing import parse_csv
from pazira_api.domain.lifecycle import (
    OPEN_NEW_HIRE,
    WITHDRAWABLE,
    DomainError,
    not_null,
    withdrawal_stage,
)
from pazira_api.domain.onboarding import People, TaskDraft
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import (
    AgendaItem,
    CheckIn,
    Contract,
    Document,
    ImportJob,
    NewHire,
    Offer,
    PortalInvite,
    ProbationReview,
    SignatureRecord,
    Task,
)
from pazira_api.pagination import paginate, total_of
from pazira_api.services import lifecycle, notify, records
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx
from pazira_api.services.hiring_directory import eligible_colleagues
from pazira_api.services.search import matches_key
from pazira_common.crypto import token_hash
from pazira_common.jalali import to_gregorian, to_jalali
from pazira_common.persian import normalize_text, search_key
from pazira_common.phone import mask_phone, normalize_phone

EMPLOYMENT_KINDS = ("temporary", "permanent", "part_time", "probation")
# where a new hire is added in Pazira itself; any other source is the product that hired the person
# and recorded the hire in Core (``core.hire.recorded``), after they accepted its offer there
OWN_SOURCES = frozenset({"manual", "csv", "mcp"})


def hired_elsewhere(hire: NewHire) -> bool:
    return hire.source not in OWN_SOURCES


WITHDRAW_REASONS = (
    "offer_declined",
    "contract_declined",
    "no_show",
    "candidate_withdrew",
    "employer_cancelled",
)
RESTORE_DAYS = 7
EDITABLE_ALWAYS = {
    "start_date",
    "manager_user_id",
    "buddy_user_id",
    "department",
    "workplace_id",
    "position_title",
    "employee_code",
    "language",
}
EDITABLE_DRAFT = {"name_fa", "mobile", "email", "employment_kind"}


async def check_quota(ctx: Ctx) -> None:
    """The billing unit is a new hire whose offer or contract was sent (product doc §12); a plan
    caps them a month or a (Jalali) year."""
    plan = await ctx.platform.entitlements(ctx.tenant_id)
    today = ctx.now.astimezone(TEHRAN).date()
    since = {
        "new_hires_per_month": today.replace(day=1),
        "new_hires_per_year": to_gregorian(to_jalali(today).year, 1, 1),
    }
    for limit, start in since.items():
        cap = plan.limits.get(limit, -1)
        if cap < 0:
            continue
        await one_at_a_time(ctx.session, f"pazira-new-hires:{ctx.tenant_id}")
        used = await ctx.session.scalar(
            select(func.count())
            .select_from(NewHire)
            .where(NewHire.invited_at >= datetime.combine(start, time(), TEHRAN))
        )
        if int(used or 0) >= cap:
            raise Problem(403, "plan-limit-reached", "Plan limit reached", limit=limit)


def _mobile(raw: str) -> str:
    mobile = normalize_phone(raw)
    if mobile is None:
        raise DomainError("validation-error", "Invalid mobile number", 422, field="mobile")
    return mobile


async def start_warnings(ctx: Ctx, start: date) -> list[dict[str, str]]:
    calendar = await org.work_calendar(ctx.session, ctx.tenant_id)
    warnings = []
    if not calendar.is_working_day(start):
        warnings.append({"code": "start_date_not_working_day"})
    if start < lifecycle.today_of(ctx):
        warnings.append({"code": "start_date_in_past"})
    return warnings


async def open_duplicate(ctx: Ctx, mobile_key: str, exclude: str | None = None) -> NewHire | None:
    stmt = select(NewHire).where(
        NewHire.mobile_key == mobile_key, NewHire.status.in_(OPEN_NEW_HIRE)
    )
    if exclude:
        stmt = stmt.where(NewHire.id != exclude)
    return (await ctx.session.scalars(stmt)).first()


async def create(
    ctx: Ctx,
    data: dict[str, Any],
    *,
    source: str = "manual",
    source_ref: dict[str, Any] | None = None,
    needs_review: bool = False,
    template_id: str | None = None,
) -> tuple[NewHire, list[dict[str, str]]]:
    mobile = _mobile(str(data.get("mobile", "")))
    mobile_key = ctx.key_of(mobile)
    duplicate = await open_duplicate(ctx, mobile_key)
    if duplicate is not None:
        raise Problem(
            409,
            "duplicate-new-hire",
            "An open new hire has the same mobile",
            possible_duplicate_of=duplicate.id,
        )
    kind = str(data.get("employment_kind") or "temporary")
    if kind not in EMPLOYMENT_KINDS:
        raise DomainError(
            "validation-error", "Unknown employment kind", 422, field="employment_kind"
        )
    start = (
        data["start_date"]
        if isinstance(data["start_date"], date)
        else date.fromisoformat(str(data["start_date"]))
    )
    members = await eligible_colleagues(ctx)
    for field in ("manager_user_id", "buddy_user_id"):
        if data.get(field) and data[field] not in members:
            raise DomainError(
                "validation-error", "Not a member of the organisation", 422, field=field
            )
    name = normalize_text(str(data["name_fa"]))
    if not name:
        raise DomainError("validation-error", "Name is required", 422, field="name_fa")
    hire = NewHire(
        id=new_id("nh"),
        tenant_id=ctx.tenant_id,
        name_fa=name,
        name_search=search_key(name),
        mobile_cipher=ctx.enc(mobile),
        mobile_key=mobile_key,
        mobile_masked=mask_phone(mobile),
        email_cipher=ctx.enc(str(data["email"])) if data.get("email") else None,
        position_title=normalize_text(str(data.get("position_title") or "")) or "—",
        department=data.get("department"),
        workplace_id=data.get("workplace_id"),
        location=data.get("location"),
        employment_kind=kind,
        manager_user_id=data.get("manager_user_id"),
        buddy_user_id=data.get("buddy_user_id"),
        start_date=start,
        source=source,
        source_ref=source_ref,
        needs_review=needs_review,
        status="draft",
        language=str(data.get("language") or "fa"),
        employee_code=data.get("employee_code"),
        created_by=ctx.actor,
    )
    ctx.session.add(hire)
    await ctx.session.flush()
    warnings = await start_warnings(ctx, start)
    if not needs_review:
        template = await lifecycle.pick_template(ctx, hire, template_id)
        await lifecycle.materialize_tasks(ctx, hire, template)
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    ctx.audit("new_hire.create", hire.id, source=source)
    return hire, warnings


def query(ctx: Ctx, filters: dict[str, Any]) -> Select[NewHire]:
    stmt = select(NewHire)
    if not ctx.access.hr:
        stmt = stmt.where(NewHire.manager_user_id == ctx.actor)
    statuses = filters.get("status") or []
    if statuses:
        stmt = stmt.where(NewHire.status.in_(statuses))
    elif not filters.get("include_closed"):
        stmt = stmt.where(NewHire.status != "withdrawn")
    if filters.get("drafts") is not None:
        stmt = stmt.where(NewHire.needs_review.is_(bool(filters["drafts"])))
    for field, column in (
        ("department", NewHire.department),
        ("location", NewHire.location),
        ("workplace_id", NewHire.workplace_id),
        ("manager_id", NewHire.manager_user_id),
        ("source", NewHire.source),
        ("readiness", NewHire.readiness),
    ):
        if filters.get(field):
            stmt = stmt.where(column == filters[field])
    if filters.get("start_from"):
        stmt = stmt.where(NewHire.start_date >= filters["start_from"])
    if filters.get("start_to"):
        stmt = stmt.where(NewHire.start_date <= filters["start_to"])
    if filters.get("q"):
        stmt = stmt.where(matches_key(str(filters["q"]), NewHire.search_text.expression))
    return stmt


async def list_hires(
    ctx: Ctx, filters: dict[str, Any], limit: int, cursor: str | None
) -> tuple[list[NewHire], str | None, int]:
    stmt = query(ctx, filters)
    total = await total_of(ctx.session, stmt)
    rows, next_cursor = await paginate(
        ctx.session,
        stmt,
        created_at=NewHire.created_at,
        id_=NewHire.id,
        limit=limit,
        cursor=cursor,
    )
    return list(rows), next_cursor, total


async def update(ctx: Ctx, hire: NewHire, patch: dict[str, Any]) -> list[dict[str, str]]:
    ctx.require_hr()
    if hire.status in {"withdrawn", "confirmed", "not_confirmed", "left"}:
        raise DomainError("invalid-transition", "This new hire is closed", 409)
    allowed = EDITABLE_ALWAYS | (EDITABLE_DRAFT if hire.status == "draft" else set())
    unknown = set(patch) - allowed
    if unknown:
        raise DomainError(
            "validation-error", "These fields cannot change now", 422, fields=sorted(unknown)
        )
    not_null(
        patch, "start_date", "name_fa", "mobile", "position_title", "language", "employment_kind"
    )
    warnings: list[dict[str, str]] = []
    members = await eligible_colleagues(ctx)
    for field in ("manager_user_id", "buddy_user_id"):
        if patch.get(field) and (
            patch[field] not in members or patch[field] == hire.resana_user_id
        ):
            raise DomainError(
                "validation-error", "Not a member of the organisation", 422, field=field
            )
    if "mobile" in patch:
        mobile = _mobile(str(patch.pop("mobile")))
        key = ctx.key_of(mobile)
        if await open_duplicate(ctx, key, exclude=hire.id):
            raise Problem(409, "duplicate-new-hire", "An open new hire has the same mobile")
        hire.mobile_cipher, hire.mobile_key, hire.mobile_masked = (
            ctx.enc(mobile),
            key,
            mask_phone(mobile),
        )
    if "email" in patch:
        email = patch.pop("email")
        hire.email_cipher = ctx.enc(str(email)) if email else None
    if "name_fa" in patch:
        hire.name_fa = normalize_text(str(patch.pop("name_fa")))
        hire.name_search = search_key(hire.name_fa)
    previous_start = hire.start_date
    people_changed = False
    for field, value in patch.items():
        if field == "start_date":
            value = value if isinstance(value, date) else date.fromisoformat(str(value))
            if value != hire.start_date:
                if hire.status != "draft" or hire.source == "kadr" or hire.contract_signed_at:
                    raise DomainError(
                        "review-required",
                        "Review the first week at /start-date before changing it",
                        409,
                    )
                warnings += await start_warnings(ctx, value)
                completed = (
                    await ctx.session.scalars(
                        select(Contract).where(
                            Contract.new_hire_id == hire.id, Contract.status == "completed"
                        )
                    )
                ).first()
                if completed is not None and completed.term_start != value:
                    warnings.append({"code": "contract_must_be_replaced"})
                people_changed = True
        if field in {"manager_user_id", "buddy_user_id"} and value != getattr(hire, field):
            people_changed = True
        setattr(hire, field, value)
    hire.version += 1
    moved: set[str] = set()
    if people_changed:
        moved = await recompute_tasks(ctx, hire, previous_start=previous_start)
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire, moved_tasks=frozenset(moved))
    ctx.audit("new_hire.update", hire.id, fields=sorted(patch))
    return warnings


async def task_drafts(ctx: Ctx, hire: NewHire, start: date) -> dict[str, TaskDraft]:
    from pazira_api.domain.onboarding import materialize
    from pazira_api.models import OnboardingTemplate

    template = (
        await ctx.session.get(OnboardingTemplate, hire.onboarding_template_id)
        if hire.onboarding_template_id
        else None
    )
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    calendar = await org.work_calendar(ctx.session, ctx.tenant_id)
    return {
        d.template_task_id: d
        for d in materialize(
            template.tasks if template else [],
            start_date=start,
            people=People(
                hr=hire.created_by,
                manager=hire.manager_user_id,
                buddy=hire.buddy_user_id,
                it=(row.employer or {}).get("it_user_id"),
                new_hire=hire.resana_user_id,
            ),
            calendar=calendar,
            insurance_due_day=row.insurance_task_due_day,
        )
    }


def deadline_after_move(
    task: Task, old: TaskDraft | None, new: TaskDraft | None
) -> tuple[date | None, bool]:
    """Return the deadline and whether it needs a durable override on this move."""
    if task.source != "template" or task.due_date_fixed or not old or not new:
        return task.due_date, False
    if task.due_date == old.due_date:
        return new.due_date, False
    # Preserve a pre-migration exception when its date coincides with the next default.
    return task.due_date, task.due_date == new.due_date


async def recompute_tasks(
    ctx: Ctx, hire: NewHire, *, previous_start: date | None = None
) -> set[str]:
    """Keep manual deadlines intact during a draft edit or reassignment."""
    moved: set[str] = set()
    drafts = await task_drafts(ctx, hire, hire.start_date)
    before = (
        await task_drafts(ctx, hire, previous_start)
        if previous_start and previous_start != hire.start_date
        else {}
    )
    tasks = (
        await ctx.session.scalars(
            select(Task).where(Task.new_hire_id == hire.id, Task.status == "pending")
        )
    ).all()
    for task in tasks:
        draft = drafts.get(task.template_task_id or "")
        if draft is None:
            continue
        original = before.get(task.template_task_id or "")
        revised, pin = deadline_after_move(task, original, draft)
        if pin:
            task.due_date_fixed = True
        if revised != task.due_date:
            task.due_date = revised
            moved.add(task.id)
        if (
            task.owner_role in {"manager", "buddy"}
            and draft.assignee_user_id != task.assignee_user_id
        ):
            task.assignee_user_id = draft.assignee_user_id
            if task.active:
                lifecycle.task_assigned_event(ctx, task)
        task.version += 1
    return moved


async def delete_draft(ctx: Ctx, hire: NewHire) -> None:
    ctx.require_hr()
    if hire.status != "draft" or hire.invited_at is not None:
        raise DomainError("invalid-transition", "Only drafts that were never invited", 409)
    for model in (Task, Document, AgendaItem):
        for row in (
            await ctx.session.scalars(select(model).where(model.new_hire_id == hire.id))
        ).all():
            await ctx.session.delete(row)
    await lifecycle.cancel_open_work(ctx, hire)
    await ctx.session.delete(hire)
    ctx.audit("new_hire.delete_draft", hire.id)


async def invite(
    ctx: Ctx, hire: NewHire, *, channels: list[str] | None = None, reason: str = "invite"
) -> dict[str, Any]:
    """One-time portal link, valid for ``portal_invite_ttl_days``; earlier links stop working."""
    if reason == "invite":
        ctx.human_only()
    if hire.status in {"withdrawn", "confirmed", "not_confirmed", "left"}:
        raise DomainError("invalid-transition", "This new hire is closed", 409)
    if hire.needs_review:
        raise DomainError("invalid-transition", "Confirm the draft first", 409)
    if hire.consent_revoked_at is not None:
        raise DomainError("consent-required", "Consent was withdrawn", 403)
    if hire.invited_at is None:
        await check_quota(ctx)
    await ctx.session.execute(
        sa_update(PortalInvite)
        .where(
            PortalInvite.new_hire_id == hire.id,
            PortalInvite.claimed_at.is_(None),
            PortalInvite.revoked_at.is_(None),
        )
        .values(revoked_at=ctx.now)
    )
    code = secrets.token_urlsafe(12)
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    expires = org.invite_expiry(ctx.now, row)
    ctx.session.add(
        PortalInvite(
            id=new_id("inv"),
            tenant_id=ctx.tenant_id,
            new_hire_id=hire.id,
            code_hash=token_hash(code),
            expires_at=expires,
            created_by=ctx.actor,
            reason=reason,
        )
    )
    if hire.status == "draft":
        lifecycle.set_status(hire, "invited", ctx.now)
    elif hire.invited_at is None:
        hire.invited_at = ctx.now
    await records.ensure_requested(ctx, hire)
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    link = f"{str(ctx.settings.portal_url).rstrip('/')}/{code}"
    employer = org.section(row, "employer")
    await notify.send(
        ctx.platform,
        template="portal_invite" if reason == "invite" else f"portal_invite_{reason}",
        org_id=ctx.tenant_id,
        phone=ctx.dec(hire.mobile_cipher),
        email=ctx.dec(hire.email_cipher) if hire.email_cipher else None,
        locale=hire.language,
        channels=[c for c in (channels or ["sms", "email"]) if c in {"sms", "email"}],  # type: ignore[misc]
        data={
            "company": employer.get("legal_name") or "",
            "position_title": hire.position_title,
            "link": link,
        },
        urgent=True,
    )
    await ctx.session.flush()
    ctx.audit("new_hire.invite", hire.id, reason=reason)
    return {"invite_expires_at": expires.isoformat(), "portal_link": link}


async def withdraw(ctx: Ctx, hire: NewHire, reason: str, note: str | None = None) -> None:
    if reason not in WITHDRAW_REASONS:
        raise DomainError("validation-error", "Unknown withdrawal reason", 422, field="reason")
    if hire.status not in WITHDRAWABLE:
        raise DomainError("invalid-transition", "Cannot withdraw now", 409)
    stage = withdrawal_stage(hire.status)
    previous = hire.status
    lifecycle.set_status(hire, "withdrawn", ctx.now)
    hire.withdrawn_from = previous
    hire.withdrawal = {
        "reason": reason,
        "at": ctx.now.isoformat(),
        "by": ctx.actor,
        "note_present": bool(note),
    }
    await ctx.session.execute(
        sa_update(Offer)
        .where(Offer.new_hire_id == hire.id, Offer.status.in_(("draft", "sent")))
        .values(status="withdrawn", withdraw_reason=reason)
    )
    await ctx.session.execute(
        sa_update(Contract)
        .where(
            Contract.new_hire_id == hire.id,
            Contract.status.in_(("draft", "approved", "sent", "employee_signed")),
        )
        .values(status="voided", void_reason=f"withdrawn:{reason}")
    )
    await ctx.session.execute(
        sa_update(PortalInvite)
        .where(PortalInvite.new_hire_id == hire.id, PortalInvite.revoked_at.is_(None))
        .values(revoked_at=ctx.now)
    )
    await lifecycle.cancel_open_work(ctx, hire)
    ctx.emit(
        "pazira.new_hire.withdrawn",
        hire.id,
        {
            "new_hire_id": hire.id,
            "tenant_id": ctx.tenant_id,
            "source_ref": hire.source_ref,
            "resana_user_id": hire.resana_user_id,
            "stage": stage,
            "reason": reason,
            "withdrawn_at": ctx.now.isoformat(),
        },
        key=hire.id,
    )
    ctx.audit("new_hire.withdraw", hire.id, reason=reason)
    await ctx.session.flush()


async def restore(ctx: Ctx, hire: NewHire) -> None:
    ctx.require_hr()
    if hire.status != "withdrawn" or not hire.withdrawal:
        raise DomainError("invalid-transition", "Not withdrawn", 409)
    withdrawn_at = hire.withdrawal.get("at")
    if withdrawn_at is None or (ctx.now - _parse(withdrawn_at)) > timedelta(days=RESTORE_DAYS):
        raise DomainError("invalid-transition", "Restore is possible for 7 days only", 409)
    key_taken = await open_duplicate(ctx, hire.mobile_key, exclude=hire.id)
    if key_taken is not None:
        raise Problem(409, "duplicate-new-hire", "An open new hire has the same mobile")
    target = hire.withdrawn_from or "draft"
    if target in {"contract_signed", "preboarding"}:
        target = "draft"  # the voided contract must be signed again
    hire.status = target
    hire.withdrawal = None
    hire.version += 1
    template = await lifecycle.pick_template(ctx, hire, hire.onboarding_template_id)
    await lifecycle.materialize_tasks(ctx, hire, template)
    if target == "offer_accepted":
        await lifecycle.activate_gate(ctx, hire, ("offer_accepted",))
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    ctx.audit("new_hire.restore", hire.id)


def _parse(value: str) -> datetime:
    return lifecycle.parse_time(value)


async def confirm_draft(ctx: Ctx, hire: NewHire, template_id: str | None = None) -> None:
    ctx.require_hr()
    ctx.human_only()
    if not hire.needs_review:
        raise DomainError("invalid-transition", "Already confirmed", 409)
    if hire.consent_revoked_at is not None:
        raise DomainError("consent-required", "Consent was withdrawn", 403)
    if hire.consent_grant_id and hire.source_ref and hired_elsewhere(hire):
        # Recheck the transfer before creating tasks, even if revocation is still in the bus.
        current = await ctx.platform.fetch_hire(
            product=hire.source, ref_id=hire.source_ref["ref_id"], org_id=ctx.tenant_id
        )
        if not current or not current.get("consent_grant_id"):
            raise DomainError("consent-required", "The hire is no longer available", 403)
        if not current.get("mobile") or ctx.key_of(_mobile(current["mobile"])) != hire.mobile_key:
            raise DomainError("conflict", "The source hire's mobile has changed", 409)
        hire.consent_grant_id = current["consent_grant_id"]
    hire.needs_review = False
    hire.version += 1
    template = await lifecycle.pick_template(ctx, hire, template_id or hire.onboarding_template_id)
    await lifecycle.materialize_tasks(ctx, hire, template)
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    ctx.audit("new_hire.confirm_draft", hire.id)


async def import_csv(ctx: Ctx, filename: str, content: str, dry_run: bool) -> ImportJob:
    ctx.require_hr()
    members = [
        {"user_id": m.user_id, "name": m.name, "email": m.email or ""}
        for m in await ctx.platform.org_members(ctx.tenant_id)
    ]
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    workplaces = org.section(row, "employer").get("workplaces", [])
    results = parse_csv(
        content, today=lifecycle.today_of(ctx), members=members, workplaces=workplaces
    )
    job = ImportJob(
        id=new_id("imp"),
        tenant_id=ctx.tenant_id,
        filename=filename[:200],
        dry_run=dry_run,
        created_by=ctx.actor,
    )
    created: list[str] = []
    report = []
    for result in results:
        errors = list(result.errors)
        if (
            not errors
            and result.values.get("mobile")
            and await open_duplicate(ctx, ctx.key_of(result.values["mobile"]))
        ):
            errors.append("duplicate_open_new_hire")
        if not errors and not dry_run:
            hire, _ = await create(ctx, result.values, source="csv")
            created.append(hire.id)
        report.append(
            {
                "row": result.row,
                "ok": not errors,
                "errors": errors,
                "name": result.values.get("name_fa"),
            }
        )
    job.rows_total = len(report)
    job.rows_ok = sum(1 for r in report if r["ok"])
    job.rows_failed = job.rows_total - job.rows_ok
    job.report = report
    job.created_new_hire_ids = created
    ctx.session.add(job)
    await ctx.session.flush()
    ctx.audit("new_hire.import", job.id, dry_run=dry_run, rows=job.rows_total)
    return job


async def timeline(ctx: Ctx, hire: NewHire) -> list[dict[str, Any]]:
    """What happened, oldest first; no document content and no amounts."""
    items: list[dict[str, Any]] = [
        {"at": hire.created_at, "kind": "created", "source": hire.source}
    ]
    stamps = (
        ("invited_at", "invited"),
        ("claimed_at", "portal_claimed"),
        ("consented_at", "consent_given"),
        ("offer_accepted_at", "offer_accepted"),
        ("contract_signed_at", "contract_completed"),
        ("started_at", "started"),
        ("onboarding_completed_at", "onboarding_completed"),
        ("probation_ended_at", "probation_ended"),
    )
    items.extend(
        {"at": getattr(hire, attr), "kind": kind} for attr, kind in stamps if getattr(hire, attr)
    )
    offers = (await ctx.session.scalars(select(Offer).where(Offer.new_hire_id == hire.id))).all()
    items.extend(
        {"at": o.sent_at, "kind": "offer_sent", "offer_id": o.id} for o in offers if o.sent_at
    )
    items.extend(
        {"at": o.responded_at, "kind": f"offer_{o.status}", "offer_id": o.id}
        for o in offers
        if o.responded_at
    )
    contracts = (
        await ctx.session.scalars(select(Contract).where(Contract.new_hire_id == hire.id))
    ).all()
    items.extend(
        {"at": c.created_at, "kind": "contract_created", "contract_id": c.id} for c in contracts
    )
    items.extend(
        {"at": c.sent_at, "kind": "contract_sent", "contract_id": c.id}
        for c in contracts
        if c.sent_at
    )
    if contracts:
        signed = await ctx.session.scalars(
            select(SignatureRecord).where(
                SignatureRecord.contract_id.in_([c.id for c in contracts])
            )
        )
        items.extend(
            {
                "at": r.signed_at,
                "kind": f"signed_by_{r.signer_role}",
                "contract_id": r.contract_id,
                "method": r.method,
            }
            for r in signed
        )
    documents = (
        await ctx.session.scalars(select(Document).where(Document.new_hire_id == hire.id))
    ).all()
    items.extend(
        {"at": d.uploaded_at, "kind": "document_uploaded", "document_kind": d.kind}
        for d in documents
        if d.uploaded_at
    )
    items.extend(
        {"at": d.reviewed_at, "kind": f"document_{d.status}", "document_kind": d.kind}
        for d in documents
        if d.reviewed_at
    )
    tasks = await ctx.session.scalars(
        select(Task).where(Task.new_hire_id == hire.id, Task.completed_at.is_not(None))
    )
    items.extend(
        {"at": t.completed_at, "kind": f"task_{t.status}", "task_id": t.id, "title": t.title_fa}
        for t in tasks
    )
    check_ins = await ctx.session.scalars(
        select(CheckIn).where(CheckIn.new_hire_id == hire.id, CheckIn.submitted_at.is_not(None))
    )
    items.extend(
        {
            "at": c.submitted_at,
            "kind": "check_in_answered",
            "milestone": c.milestone,
            "respondent": c.respondent,
        }
        for c in check_ins
    )
    review = (
        await ctx.session.scalars(
            select(ProbationReview).where(
                ProbationReview.new_hire_id == hire.id, ProbationReview.decided_at.is_not(None)
            )
        )
    ).first()
    if review is not None and review.decided_at:
        items.append(
            {"at": review.decided_at, "kind": "probation_decided", "decision": review.decision}
        )
    if hire.withdrawal:
        items.append(
            {
                "at": _parse(hire.withdrawal["at"]),
                "kind": "withdrawn",
                "reason": hire.withdrawal["reason"],
            }
        )
    return sorted(items, key=lambda item: item["at"])


async def draft_queue(
    ctx: Ctx, *, q: str | None, source: str | None, focus: str | None, offset: int, limit: int
) -> tuple[list[NewHire], int]:
    """Give the HR workspace and its assistant the same search, scope and stable order."""
    ctx.require_hr()
    stmt = select(NewHire).where(NewHire.needs_review.is_(True), NewHire.status == "draft")
    if q and q.strip():
        stmt = stmt.where(matches_key(q, NewHire.search_text.expression))
    if source:
        stmt = stmt.where(NewHire.source == source)
    if focus:
        stmt = stmt.where(NewHire.id == focus)
    count = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await ctx.session.scalars(
        stmt.order_by(NewHire.created_at.desc(), NewHire.id.desc())
        .offset(min(offset, count or 0))
        .limit(limit)
    )
    return list(rows), count or 0


async def drafts_count(ctx: Ctx) -> int:
    return int(
        await ctx.session.scalar(
            select(func.count())
            .select_from(NewHire)
            .where(and_(NewHire.needs_review.is_(True), NewHire.status == "draft"))
        )
        or 0
    )


async def starting_soon(ctx: Ctx, days: int) -> list[NewHire]:
    today = lifecycle.today_of(ctx)
    stmt = query(ctx, {}).where(
        NewHire.start_date >= today,
        NewHire.start_date <= today + timedelta(days=days),
        or_(NewHire.status.in_(OPEN_NEW_HIRE)),
    )
    return list((await ctx.session.scalars(stmt.order_by(NewHire.start_date))).all())
