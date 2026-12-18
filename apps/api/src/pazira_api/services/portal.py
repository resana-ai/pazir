"""The new hire's mobile portal (``pazira-portal``, product doc §3 "پرتال نیروی جدید").

The invite link is claimed by the logged-in Resana account whose verified mobile is the one HR
registered; a mismatch stops everything ("contact HR"). Consent to processing comes first: without
it only the offer is visible. Steps can be continued from anywhere.
"""

import hashlib
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy import update as sa_update

from pazira_api import filelinks
from pazira_api.db import set_tenant
from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem
from pazira_api.models import (
    AgendaItem,
    BankAccount,
    CheckIn,
    CheckInTemplate,
    Contract,
    Document,
    EquipmentItem,
    NewHire,
    PersonalInfo,
    PortalInvite,
    Task,
    TemplateVersion,
    Upload,
)
from pazira_api.services import (
    checkins,
    contracts,
    letters,
    lifecycle,
    notify,
    offers,
    onboarding,
    records,
    stepup,
)
from pazira_api.services import settings as org
from pazira_api.services.context import PortalCtx
from pazira_common.crypto import token_hash

CONSENT_VERSION = "2026-10"
CONSENT_DATA = ["identity", "contact", "contract", "bank_account", "documents", "check_ins"]


async def hire_of(ctx: PortalCtx, *, for_update: bool = False) -> NewHire:
    return await lifecycle.get_hire(ctx, ctx.new_hire_id, for_update=for_update)


async def claim(ctx: PortalCtx, code: str) -> dict[str, Any]:
    """Bind the invite to the logged-in account after the same-mobile check."""
    session = ctx.session
    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    invite = (
        await session.scalars(
            select(PortalInvite).where(PortalInvite.code_hash == token_hash(code.strip()))
        )
    ).first()
    hire = await session.get(NewHire, invite.new_hire_id) if invite else None
    await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
    if invite is None or hire is None or hire.status == "withdrawn":
        raise DomainError("invite-invalid", "The invite link is invalid or expired", 410)
    already_mine = invite.claimed_at is not None and hire.resana_user_id == ctx.actor
    if not already_mine and (
        invite.revoked_at is not None
        or invite.claimed_at is not None
        or invite.expires_at < ctx.now
    ):
        raise DomainError("invite-invalid", "The invite link is invalid or expired", 410)
    await set_tenant(session, hire.tenant_id)
    ctx.tenant_id, ctx.new_hire_id = hire.tenant_id, hire.id
    user = await ctx.platform.get_user(ctx.actor)
    if user.phone != ctx.dec(hire.mobile_cipher):
        ctx.audit("portal.mobile_mismatch", hire.id)
        raise DomainError(
            "mobile-mismatch", "The account's mobile differs from the registered one", 409
        )
    if hire.resana_user_id and hire.resana_user_id != ctx.actor:
        raise DomainError("invite-invalid", "This onboarding is linked to another account", 410)
    if not already_mine:
        invite.claimed_at = ctx.now
        hire.resana_user_id, hire.claimed_at = ctx.actor, hire.claimed_at or ctx.now
        hire.version += 1
        await session.execute(
            sa_update(Task)
            .where(Task.new_hire_id == hire.id, Task.owner_role == "new_hire")
            .values(assignee_user_id=ctx.actor, unassigned_fallback=False)
        )
        await records.ensure_requested(ctx, hire)
        await lifecycle.replan(ctx, hire)
        ctx.audit("portal.claim", hire.id)
    return {"new_hire_id": hire.id, "consent_required": hire.consented_at is None}


async def give_consent(ctx: PortalCtx, accepted: bool, version: str) -> NewHire:
    hire = await hire_of(ctx, for_update=True)
    if not accepted:
        raise DomainError("consent-required", "Consent is required first", 403)
    if version != CONSENT_VERSION:
        raise DomainError(
            "conflict",
            "The consent text changed; read it again",
            409,
            current_version=CONSENT_VERSION,
        )
    if hire.consented_at is None:
        hire.consent_grant_id = await ctx.platform.create_grant(
            subject=ctx.actor,
            org_id=hire.tenant_id,
            purpose="pazira.onboarding",
            data=CONSENT_DATA,
            key=f"consent:{hire.id}:{version}",
        )
        hire.consented_at, hire.consent_revoked_at = ctx.now, None
        hire.version += 1
        ctx.audit("portal.consent", hire.id, version=version)
    return hire


def consent_text() -> dict[str, Any]:
    """What each piece of data is for, who sees it and for how long (shown before consent)."""
    return {
        "version": CONSENT_VERSION,
        "items": [
            {
                "data": "identity",
                "purpose": records.FIELD_PURPOSES["national_id"],
                "seen_by": "hr",
                "retention": "after_probation_90_days",
            },
            {
                "data": "bank_account",
                "purpose": records.FIELD_PURPOSES["sheba"],
                "seen_by": "named_readers",
                "retention": "after_probation_90_days",
            },
            {
                "data": "documents",
                "purpose": {
                    "fa": "پرونده‌ی پرسنلی و الزام قانونی",
                    "en": "Personnel file and legal duties",
                },
                "seen_by": "named_readers",
                "retention": "per_document",
            },
            {
                "data": "contract",
                "purpose": {
                    "fa": "قرارداد کار و ردپای امضا",
                    "en": "Employment contract and signing trail",
                },
                "seen_by": "hr_and_signatory",
                "retention": "legal_hold",
            },
            {
                "data": "check_ins",
                "purpose": {
                    "fa": "بهبود آنبوردینگ؛ متن آزاد فقط برای HR",
                    "en": "Improving onboarding; free text for HR only",
                },
                "seen_by": "hr",
                "retention": "12_months",
            },
        ],
    }


async def me(ctx: PortalCtx) -> dict[str, Any]:
    hire = await hire_of(ctx)
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    employer, portal = org.section(row, "employer"), org.section(row, "portal")
    steps = await _steps(ctx, hire) if hire.consented_at else []
    next_step = next((s["key"] for s in steps if s["status"] in {"todo", "action"}), None)
    return {
        "new_hire_id": hire.id,
        "name_fa": hire.name_fa,
        "position_title": hire.position_title,
        "start_date": hire.start_date,
        "status": hire.status,
        "language": hire.language,
        "company": employer.get("legal_name") or "",
        "welcome": portal.get("welcome_en" if hire.language == "en" else "welcome_fa") or None,
        "hr_contact": portal.get("hr_contact") or None,
        "consent_required": hire.consented_at is None,
        "consent": consent_text(),
        "steps": steps,
        "next_step": next_step,
        "progress": round(100 * sum(1 for s in steps if s["status"] == "done") / len(steps))
        if steps
        else 0,
    }


async def _count(ctx: PortalCtx, stmt: Any) -> int:
    return int(await ctx.session.scalar(stmt) or 0)


async def _steps(ctx: PortalCtx, hire: NewHire) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    offer = await offers.current_offer(ctx, hire.id)
    if offer is not None:
        steps.append(
            {
                "key": "offer",
                "status": "done"
                if offer.status == "accepted"
                else "action"
                if offer.status == "sent"
                else "closed",
            }
        )
    contract = (
        await ctx.session.scalars(
            select(Contract)
            .where(
                Contract.new_hire_id == hire.id,
                Contract.status.in_(("sent", "employee_signed", "completed")),
            )
            .order_by(Contract.created_at.desc())
        )
    ).first()
    profile = await ctx.session.get(PersonalInfo, hire.id)
    pending_contract = (
        await ctx.session.scalars(
            select(Contract).where(
                Contract.new_hire_id == hire.id, Contract.status.in_(("draft", "approved"))
            )
        )
    ).first()
    if pending_contract is not None:
        version = await ctx.session.get(TemplateVersion, pending_contract.template_version_id)
        needs = {f["name"] for f in (version.variables_schema if version else [])}
        if needs & contracts.PERSONAL_FIELDS:
            steps.append({"key": "contract_info", "status": "done" if profile else "todo"})
    steps.append(
        {
            "key": "contract",
            "status": "waiting"
            if contract is None
            else "done"
            if contract.status in {"employee_signed", "completed"}
            else "action",
        }
    )
    steps.append({"key": "profile", "status": "done" if profile else "todo"})
    bank = await ctx.session.get(BankAccount, hire.id)
    steps.append({"key": "bank", "status": "done" if bank else "todo"})
    waiting_docs = await _count(
        ctx,
        select(func.count())
        .select_from(Document)
        .where(Document.new_hire_id == hire.id, Document.status.in_(("requested", "rejected"))),
    )
    total_docs = await _count(
        ctx,
        select(func.count())
        .select_from(Document)
        .where(Document.new_hire_id == hire.id, Document.status != "purged"),
    )
    steps.append(
        {
            "key": "documents",
            "status": "todo" if waiting_docs else "done" if total_docs else "waiting",
            "remaining": waiting_docs,
        }
    )
    to_ack = await _count(
        ctx,
        select(func.count())
        .select_from(EquipmentItem)
        .where(
            EquipmentItem.new_hire_id == hire.id,
            EquipmentItem.status == "handed_over",
            EquipmentItem.acknowledged_at.is_(None),
        ),
    )
    items = await _count(
        ctx,
        select(func.count()).select_from(EquipmentItem).where(EquipmentItem.new_hire_id == hire.id),
    )
    if items:
        steps.append(
            {
                "key": "equipment",
                "status": "action"
                if to_ack
                else "done"
                if not await _count(
                    ctx,
                    select(func.count())
                    .select_from(EquipmentItem)
                    .where(
                        EquipmentItem.new_hire_id == hire.id,
                        EquipmentItem.acknowledged_at.is_(None),
                    ),
                )
                else "waiting",
            }
        )
    published = await _count(
        ctx,
        select(func.count())
        .select_from(AgendaItem)
        .where(AgendaItem.new_hire_id == hire.id, AgendaItem.published_at.is_not(None)),
    )
    steps.append({"key": "first_week", "status": "done" if published else "waiting"})
    steps.append({"key": "team", "status": "done" if hire.manager_user_id else "waiting"})
    open_checkins = await _count(
        ctx,
        select(func.count())
        .select_from(CheckIn)
        .where(
            CheckIn.new_hire_id == hire.id,
            CheckIn.respondent == "new_hire",
            CheckIn.status == "open",
        ),
    )
    steps.append({"key": "check_ins", "status": "action" if open_checkins else "waiting"})
    return steps


# --- offer ---------------------------------------------------------------------------------------


async def offer_view(ctx: PortalCtx) -> dict[str, Any]:
    hire = await hire_of(ctx)
    offer = await offers.current_offer(ctx, hire.id)
    if offer is None:
        raise Problem(404, "not-found", "No offer")
    link = None
    if offer.document_file_key:
        link, _ = filelinks.issue(
            ctx.settings.secret_bytes,
            str(ctx.settings.public_url),
            tenant_id=ctx.tenant_id,
            key=offer.document_file_key,
            content_type="application/pdf",
            filename="offer.pdf",
            issued_to=ctx.actor,
            now=ctx.now,
            seconds=ctx.settings.file_link_seconds,
        )
    return {
        "id": offer.id,
        "status": offer.status,
        "summary": offer.summary,
        "compensation": offers.compensation(ctx, offer),
        "conditions": offer.conditions,
        "expires_at": offer.expires_at,
        "responded_at": offer.responded_at,
        "document_url": link,
    }


# --- contract ------------------------------------------------------------------------------------


async def contract_view(ctx: PortalCtx) -> dict[str, Any]:
    hire = await hire_of(ctx)
    contract = await contracts.employee_view(ctx, hire, None)
    records_ = await contracts.signatures(ctx, contract.id)
    signatory = await contracts.default_signatory(ctx, contract)
    products = await ctx.platform.active_products(hire.tenant_id)
    return {
        **contracts.summary(ctx, contract, full=False),
        "body_html": contracts.body_html(ctx, contract),
        "viewed_to_end": contract.employee_viewed_at is not None,
        "employer_first": contracts.employer_first(signatory),
        "signers": [
            {
                "role": "employee",
                "status": "signed"
                if any(r.signer_role == "employee" for r in records_)
                else "pending",
                "mobile_masked": hire.mobile_masked,
            },
            {
                "role": "employer",
                "status": "signed"
                if any(r.signer_role == "employer" for r in records_)
                else "waiting",
            },
        ],
        "method_label": "امضای الکترونیکی ساده با کد پیامکی",
        "separ_available": "separ" in products,
    }


async def contract_pdf(ctx: PortalCtx) -> dict[str, Any]:
    hire = await hire_of(ctx)
    contract = await contracts.employee_view(ctx, hire, None)
    if not contract.pdf_file_key:
        raise DomainError("pdf-not-ready", "The contract PDF is still being rendered", 409)
    url, expires = filelinks.issue(
        ctx.settings.secret_bytes,
        str(ctx.settings.public_url),
        tenant_id=ctx.tenant_id,
        key=contract.pdf_file_key,
        content_type="application/pdf",
        filename=f"contract-{contract.id}.pdf",
        issued_to=ctx.actor,
        now=ctx.now,
        seconds=ctx.settings.file_link_seconds,
        disposition="attachment",
    )
    return {"url": url, "expires_at": expires}


async def separ_handoff(ctx: PortalCtx) -> dict[str, Any]:
    """One-way handoff of the same PDF to Separ, by the new hire's own choice. Deliberately not
    written to the timeline, reports, events or anything HR can see."""
    hire = await hire_of(ctx)
    if "separ" not in await ctx.platform.active_products(hire.tenant_id):
        raise Problem(404, "not-found", "Separ is not available")
    contract = await contracts.employee_view(ctx, hire, None)
    if not contract.pdf_file_key:
        raise DomainError("pdf-not-ready", "The contract PDF is still being rendered", 409)
    content = await ctx.vault.get(ctx.tenant_id, contract.pdf_file_key)
    stored = await ctx.platform.upload_file(
        content=content,
        filename="contract.pdf",
        content_type="application/pdf",
        purpose="separ.contract_review",
        org_id=None,
    )
    url = await ctx.platform.handoff_document(
        user_id=ctx.actor, product="separ", file_id=stored.file_id, purpose="contract_review"
    )
    return {"url": url}


# --- equipment -----------------------------------------------------------------------------------


async def equipment(ctx: PortalCtx) -> list[EquipmentItem]:
    return list(
        (
            await ctx.session.scalars(
                select(EquipmentItem)
                .where(
                    EquipmentItem.new_hire_id == ctx.new_hire_id,
                    EquipmentItem.status == "handed_over",
                )
                .order_by(EquipmentItem.handed_over_at)
            )
        ).all()
    )


def _equipment_digest(item: EquipmentItem) -> str:
    return hashlib.sha256(f"{item.id}|{item.description}|{item.serial_no}".encode()).hexdigest()


async def acknowledge(
    ctx: PortalCtx, item_id: str, challenge_id: str | None, code: str | None
) -> dict[str, Any]:
    """Confirm receipt; a high-value item needs a step-up code first."""
    hire = await hire_of(ctx)
    item = (
        await ctx.session.scalars(
            select(EquipmentItem)
            .where(EquipmentItem.id == item_id, EquipmentItem.new_hire_id == hire.id)
            .with_for_update()
        )
    ).first()
    if item is None or item.status != "handed_over":
        raise Problem(404, "not-found", "Not found")
    if item.acknowledged_at is not None:
        return {"status": "acknowledged", "acknowledged_at": item.acknowledged_at}
    method = "click"
    if item.high_value:
        digest = _equipment_digest(item)
        if not (challenge_id and code):
            challenge = await stepup.issue(
                ctx,
                subject_id=item.id,
                purpose="equipment",
                signer_role="employee",
                document_sha256=digest,
                destination=ctx.dec(hire.mobile_cipher),
            )
            return {
                "status": "code_required",
                "challenge_id": challenge.id,
                "expires_at": challenge.expires_at,
            }
        await stepup.verify(
            ctx,
            challenge_id=challenge_id,
            subject_id=item.id,
            purpose="equipment",
            signer_role="employee",
            code=code,
            document_sha256=digest,
        )
        method = "otp"
    item.acknowledged_at, item.ack_method = ctx.now, method
    item.ack_evidence = {"at": ctx.now.isoformat(), "ip": ctx.ip, "user_agent": ctx.user_agent}
    item.version += 1
    await ctx.session.flush()
    ctx.audit("equipment.acknowledge", item.id, method=method)
    remaining = await _count(
        ctx,
        select(func.count())
        .select_from(EquipmentItem)
        .where(EquipmentItem.new_hire_id == hire.id, EquipmentItem.acknowledged_at.is_(None)),
    )
    if not remaining:
        items = await equipment(ctx)
        listing = "، ".join(
            i.description + (f" ({i.serial_no})" if i.serial_no else "") for i in items
        )
        await letters.issue(ctx, hire, "equipment_receipt", {"items": listing}, publish=True)
    return {"status": "acknowledged", "acknowledged_at": item.acknowledged_at}


# --- tasks, first week, team, check-ins, letters -------------------------------------------------


async def my_tasks(ctx: PortalCtx) -> list[Task]:
    return list(
        (
            await ctx.session.scalars(
                select(Task)
                .where(
                    Task.new_hire_id == ctx.new_hire_id,
                    Task.owner_role == "new_hire",
                    Task.active.is_(True),
                    Task.assignee_user_id == ctx.actor,
                    Task.status.in_(("pending", "done")),
                )
                .order_by(Task.due_date)
            )
        ).all()
    )


async def update_my_task(ctx: PortalCtx, task_id: str, status: str) -> Task:
    hire = await hire_of(ctx)
    task = (
        await ctx.session.scalars(
            select(Task)
            .where(
                Task.id == task_id,
                Task.new_hire_id == hire.id,
                Task.owner_role == "new_hire",
                Task.assignee_user_id == ctx.actor,
                Task.active.is_(True),
                Task.status.in_(("pending", "done")),
            )
            .with_for_update()
        )
    ).first()
    if task is None:
        raise Problem(404, "not-found", "Not found")
    if status not in {"done", "pending"}:
        raise DomainError("validation-error", "Status is done or pending", 422)
    return await onboarding.update_task(ctx, task, hire, {"status": status})


async def first_week(ctx: PortalCtx) -> dict[str, Any]:
    hire = await hire_of(ctx)
    items = await onboarding.agenda_items(ctx, hire.id, published_only=True)
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    employer = org.section(row, "employer")
    workplace = next(
        (w for w in employer.get("workplaces", []) if w.get("id") == hire.workplace_id), None
    )
    return {
        "start_date": hire.start_date,
        "address": (workplace or {}).get("address") or employer.get("address") or None,
        "items": [
            {
                "id": i.id,
                "starts_at": i.starts_at,
                "ends_at": i.ends_at,
                "title": i.title,
                "place": i.place,
                "meeting_url": i.meeting_url,
            }
            for i in items
        ],
    }


async def team_view(ctx: PortalCtx) -> dict[str, Any]:
    hire = await hire_of(ctx)
    members = {m.user_id: m for m in await ctx.platform.org_members(ctx.tenant_id)}

    def person(user_id: str | None, role: str, intro: str | None = None) -> dict[str, Any] | None:
        member = members.get(user_id or "")
        if member is None:
            return None
        return {
            "user_id": member.user_id,
            "name": member.name,
            "title": member.title,
            "avatar_url": member.avatar_url,
            "role": role,
            "intro": intro,
        }

    teammates = [person(t.user_id, t.role, t.intro) for t in await onboarding.team(ctx, hire.id)]
    return {
        "manager": person(hire.manager_user_id, "manager"),
        "buddy": person(hire.buddy_user_id, "buddy"),
        "team": [t for t in teammates if t],
    }


async def my_checkins(ctx: PortalCtx) -> list[dict[str, Any]]:
    hire = await hire_of(ctx)
    rows = (
        await ctx.session.scalars(
            select(CheckIn)
            .where(CheckIn.new_hire_id == hire.id, CheckIn.respondent == "new_hire")
            .order_by(CheckIn.opens_on)
        )
    ).all()
    result = []
    for row in rows:
        data = checkins.view(ctx, row, hire)
        template = await ctx.session.get(CheckInTemplate, row.template_id)
        data["questions"] = template.questions if template else []
        result.append(data)
    return result


async def answer_checkin(
    ctx: PortalCtx, checkin_id: str, answers: dict[str, Any], share: bool | None
) -> dict[str, Any]:
    row, hire = await checkins.get(ctx, checkin_id, for_update=True)
    if row.new_hire_id != ctx.new_hire_id or row.respondent != "new_hire":
        raise Problem(404, "not-found", "Not found")
    await checkins.answer(ctx, row, answers, share)
    return checkins.view(ctx, row, hire)


async def my_letters(ctx: PortalCtx) -> list[dict[str, Any]]:
    result = []
    for letter in await letters.for_hire(ctx, ctx.new_hire_id, published_only=True):
        url = None
        if letter.file_key:
            url, _ = filelinks.issue(
                ctx.settings.secret_bytes,
                str(ctx.settings.public_url),
                tenant_id=ctx.tenant_id,
                key=letter.file_key,
                content_type="application/pdf",
                filename=f"{letter.kind}.pdf",
                issued_to=ctx.actor,
                now=ctx.now,
                seconds=ctx.settings.file_link_seconds,
                disposition="attachment",
            )
        result.append(
            {
                "id": letter.id,
                "kind": letter.kind,
                "published_at": letter.published_at,
                "body_html": ctx.dec(letter.body_cipher),
                "pdf_url": url,
            }
        )
    return result


async def data_request(ctx: PortalCtx, kind: str) -> dict[str, Any]:
    """Export: an immediate copy of the person's own data. Erase: forwarded to HR and Core's DSR
    process, because the signed contract stays under the employer's legal hold."""
    from pazira_api.services import privacy

    hire = await hire_of(ctx)
    if kind == "export":
        content = await privacy.subject_archive(ctx, hire)
        key = f"{ctx.tenant_id}/exports/self-{hire.id}-{ctx.now:%Y%m%d%H%M%S}.zip"
        await ctx.vault.put(ctx.tenant_id, key, content, "application/zip")
        url, expires = filelinks.issue(
            ctx.settings.secret_bytes,
            str(ctx.settings.public_url),
            tenant_id=ctx.tenant_id,
            key=key,
            content_type="application/zip",
            filename="my-data.zip",
            issued_to=ctx.actor,
            now=ctx.now,
            seconds=15 * 60,
            disposition="attachment",
        )
        ctx.audit("portal.data_export", hire.id)
        return {"status": "ready", "url": url, "expires_at": expires}
    if kind == "erase":
        if hire.created_by and not hire.created_by.startswith("service:"):
            await notify.send(
                ctx.platform,
                template="erasure_requested",
                org_id=ctx.tenant_id,
                user_id=hire.created_by,
                channels=["in_app", "email"],
                data={
                    "new_hire_name": hire.name_fa,
                    "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}",
                },
                key=f"erasure:{hire.id}:{ctx.now.date()}",
            )
        ctx.audit("portal.erasure_requested", hire.id)
        return {
            "status": "forwarded",
            "retained": ["signed_contract"],
            "retention_reason": "legal_hold",
        }
    raise DomainError("validation-error", "Kind is export or erase", 422, field="kind")


async def documents(ctx: PortalCtx) -> list[dict[str, Any]]:
    rows = await records.list_documents(ctx, ctx.new_hire_id)
    uploads = {
        u.document_id: u
        for u in (
            await ctx.session.scalars(
                select(Upload).where(
                    Upload.new_hire_id == ctx.new_hire_id,
                    Upload.status == "open",
                    Upload.expires_at > ctx.now,
                )
            )
        ).all()
    }
    result = []
    for doc in rows:
        data = records.document_view(doc, detail=False)
        data["extraction"] = doc.extraction if doc.status == "uploaded" else None
        open_upload = uploads.get(doc.id)
        data["open_upload"] = (
            {
                "id": open_upload.id,
                "chunks_total": open_upload.chunks_total,
                "received": await records.received_chunks(ctx, open_upload.id),
            }
            if open_upload
            else None
        )
        result.append(data)
    return result
