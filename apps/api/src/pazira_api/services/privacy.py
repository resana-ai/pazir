"""Privacy by code (product doc §5 "نگه‌داری و حذف داده", §10): data subject requests, consent
withdrawal and the daily retention policy, always respecting the employer's legal hold.

Signed contracts, their signing trail and probation decisions stay under the employer's legal
hold (the person is told why and gets their copy in the export); everything else is erased.
"""

import base64
import io
import json
import zipfile
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.events.aside import answer
from pazira_api.models import (
    AgendaItem,
    BankAccount,
    CheckIn,
    Contract,
    Document,
    DsrRecord,
    EquipmentItem,
    JourneyTimer,
    Letter,
    NewHire,
    Offer,
    OrgSettings,
    PersonalInfo,
    PortalInvite,
    ProbationReview,
    SignatureChallenge,
    Task,
    TeamIntro,
    Upload,
    UploadChunk,
)
from pazira_api.receipts import redact_responses
from pazira_api.runtime import Runtime, bypass, tenant_ctx
from pazira_api.services import lifecycle, notify, records
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx
from pazira_common.crypto import contact_key
from pazira_common.phone import normalize_phone

log = structlog.get_logger()

KEPT_UNDER_HOLD = ("signed_contract", "signature_trail", "probation_decision")


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def readable(archive: bytes) -> dict[str, Any]:
    """The person's archive as JSON: Core merges every product's export and reads only JSON.
    Contracts and documents are kept whole, base64 encoded."""
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        return {
            name: json.loads(opened.read(name))
            if name.endswith(".json")
            else {"encoding": "base64", "content": base64.b64encode(opened.read(name)).decode()}
            for name in opened.namelist()
        }


async def subject_archive(ctx: Ctx, hire: NewHire) -> bytes:
    """Everything Pazira holds about this person in this organisation, for the person."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "onboarding.json",
            _json(
                {
                    "name_fa": hire.name_fa,
                    "mobile": ctx.dec(hire.mobile_cipher),
                    "email": ctx.dec(hire.email_cipher) if hire.email_cipher else None,
                    "position_title": hire.position_title,
                    "start_date": hire.start_date,
                    "status": hire.status,
                    "consented_at": hire.consented_at,
                }
            ),
        )
        info = await ctx.session.get(PersonalInfo, hire.id)
        if info is not None:
            archive.writestr("personal_info.json", ctx.dec(info.data_cipher))
        bank = await ctx.session.get(BankAccount, hire.id)
        if bank is not None:
            archive.writestr(
                "bank_account.json",
                _json({"sheba": ctx.dec(bank.sheba_cipher), "bank_name": bank.bank_name}),
            )
        for contract in (
            await ctx.session.scalars(
                select(Contract).where(
                    Contract.new_hire_id == hire.id,
                    Contract.status.in_(("completed", "superseded", "sent", "employee_signed")),
                )
            )
        ).all():
            if contract.pdf_file_key:
                archive.writestr(
                    f"contracts/{contract.id}.pdf",
                    await ctx.vault.get(ctx.tenant_id, contract.pdf_file_key),
                )
        for doc in (
            await ctx.session.scalars(select(Document).where(Document.new_hire_id == hire.id))
        ).all():
            if doc.file_key:
                archive.writestr(
                    f"documents/{doc.kind}-{doc.id}",
                    await ctx.vault.get(ctx.tenant_id, doc.file_key),
                )
        checkins = (
            await ctx.session.scalars(
                select(CheckIn).where(
                    CheckIn.new_hire_id == hire.id, CheckIn.respondent == "new_hire"
                )
            )
        ).all()
        archive.writestr(
            "check_ins.json",
            _json(
                [
                    {
                        "milestone": c.milestone,
                        "answers": c.answers,
                        "free_text": json.loads(ctx.dec(c.free_text_cipher))
                        if c.free_text_cipher
                        else None,
                        "submitted_at": c.submitted_at,
                    }
                    for c in checkins
                ]
            ),
        )
        for letter in (
            await ctx.session.scalars(
                select(Letter).where(
                    Letter.new_hire_id == hire.id, Letter.published_at.is_not(None)
                )
            )
        ).all():
            archive.writestr(f"letters/{letter.kind}-{letter.id}.html", ctx.dec(letter.body_cipher))
        archive.writestr(
            "README.txt",
            (
                "This archive holds your data in Pazira (Resana AI). Your signed contract and its "
                "signing trail are kept by your employer under legal hold.\n"
            ),
        )
    return buffer.getvalue()


async def erase_hire(ctx: Ctx, hire: NewHire, *, full: bool) -> dict[str, Any]:
    """Erase what is not under legal hold. ``full`` (withdrawn people, after 30 days) removes the
    record entirely; otherwise the signed contract, its trail and the decision remain."""
    settings_row = await ctx.session.get(OrgSettings, ctx.tenant_id)
    if settings_row is not None and settings_row.legal_hold:
        return {"new_hire_id": hire.id, "status": "retained", "reason": "legal_hold"}
    await redact_responses(ctx)
    erased: list[str] = []
    for doc in (
        await ctx.session.scalars(select(Document).where(Document.new_hire_id == hire.id))
    ).all():
        if doc.file_key:
            await ctx.vault.delete(doc.file_key)
        await ctx.session.delete(doc)
    erased.append("documents")
    upload_ids = select(Upload.id).where(Upload.new_hire_id == hire.id)
    await ctx.session.execute(delete(UploadChunk).where(UploadChunk.upload_id.in_(upload_ids)))
    for model in (
        Upload,
        PersonalInfo,
        BankAccount,
        CheckIn,
        TeamIntro,
        AgendaItem,
        EquipmentItem,
        PortalInvite,
        JourneyTimer,
    ):
        await ctx.session.execute(delete(model).where(model.new_hire_id == hire.id))
    erased += ["personal_info", "bank_account", "check_ins", "first_week", "equipment"]
    await ctx.session.execute(delete(Offer).where(Offer.new_hire_id == hire.id))
    contracts = (
        await ctx.session.scalars(select(Contract).where(Contract.new_hire_id == hire.id))
    ).all()
    kept_contracts = 0
    for contract in contracts:
        signed = contract.status in {"completed", "superseded"}
        if signed and not full:
            kept_contracts += 1
            continue
        for key in (contract.pdf_file_key, contract.certificate_file_key):
            if key:
                try:
                    await ctx.vault.delete(key)
                except PermissionError:  # object lock: the signed copy outlives this record
                    log.info("object_locked", contract_id=contract.id)
        await ctx.session.execute(
            delete(SignatureChallenge).where(SignatureChallenge.contract_id == contract.id)
        )
        await ctx.session.delete(contract)
    for review in (
        await ctx.session.scalars(
            select(ProbationReview).where(ProbationReview.new_hire_id == hire.id)
        )
    ).all():
        if review.decided_at and not full:
            review.form, review.decision_note_cipher = {}, None
        else:
            await ctx.session.delete(review)
    if full:
        await ctx.session.execute(delete(Task).where(Task.new_hire_id == hire.id))
        await ctx.session.execute(delete(Letter).where(Letter.new_hire_id == hire.id))
        await ctx.session.delete(hire)
        status = "erased"
    else:
        await ctx.session.execute(
            delete(Task).where(Task.new_hire_id == hire.id, Task.status == "pending")
        )
        hire.email_cipher = None
        hire.consented_at, hire.consent_revoked_at = None, ctx.now
        hire.version += 1
        status = "erased_except_legal_hold"
    await ctx.session.flush()
    ctx.audit("privacy.erase", hire.id, full=full, kept_contracts=kept_contracts)
    return {
        "new_hire_id": hire.id,
        "status": status,
        "erased": erased,
        "retained": list(KEPT_UNDER_HOLD) if kept_contracts else [],
    }


# an erasure Pazira starts itself when Core deletes an account (``core.user.deleted``); Core's own
# request for the same deletion (``core.dsr.requested``) is the one reported back
ACCOUNT_DELETED = "user-deleted:"


def from_core(dsr_id: str) -> bool:
    """Whether ``dsr_id`` is a request of Core's, answered on ``/dsr/{id}/result``."""
    return not dsr_id.startswith(ACCOUNT_DELETED)


async def hires_of_subject(
    session: AsyncSession, runtime: Runtime, user_id: str | None, phones: Sequence[str] = ()
) -> list[NewHire]:
    """Every onboarding of this person across organisations (system session): linked to their
    Resana account, or registered with one of their mobiles (blind index per organisation)."""
    await bypass(session)
    found = (
        {
            h.id: h
            for h in (
                await session.scalars(select(NewHire).where(NewHire.resana_user_id == user_id))
            ).all()
        }
        if user_id
        else {}
    )
    mobiles = {m for m in (normalize_phone(p) for p in phones) if m}
    if mobiles:
        tenants = (await session.scalars(select(NewHire.tenant_id).distinct())).all()
        secret = runtime.settings.secret_bytes
        keys = {contact_key(secret, tenant, mobile) for tenant in tenants for mobile in mobiles}
        for hire in await session.scalars(select(NewHire).where(NewHire.mobile_key.in_(keys))):
            found.setdefault(hire.id, hire)
    return list(found.values())


async def process_dsr(
    session: AsyncSession,
    runtime: Runtime,
    dsr_id: str,
    kind: str,
    user_id: str | None,
    phones: Sequence[str] = (),
) -> DsrRecord:
    """``core.dsr.requested`` / ``core.user.deleted``: export or erase, then report to Core."""
    await bypass(session)
    existing = await session.get(DsrRecord, dsr_id)
    if existing is not None and existing.status in {"completed", "scheduled"}:
        return existing
    hires = await hires_of_subject(session, runtime, user_id, phones)
    subject = user_id or (f"contact:{len(phones)}" if phones else "unknown")
    summary: dict[str, Any] = {"organisations": len({h.tenant_id for h in hires}), "items": []}
    export_file_id = None
    status = "completed"
    if kind == "export":
        organisations: dict[str, list[dict[str, Any]]] = {}
        for hire in hires:
            ctx = await tenant_ctx(runtime, session, hire.tenant_id)
            organisations.setdefault(hire.tenant_id, []).append(
                readable(await subject_archive(ctx, hire))
            )
            summary["items"].append({"new_hire_id": hire.id, "status": "exported"})
        stored = await runtime.platform.upload_file(
            content=_json({"product": "pazira", "organisations": organisations}).encode(),
            filename=f"pazira-{dsr_id}.json",
            content_type="application/json",
            purpose="dsr_export",
            org_id=None,
        )
        export_file_id = stored.file_id
    else:
        for hire in hires:
            ctx = await tenant_ctx(runtime, session, hire.tenant_id)
            if hire.status in {"onboarding", "probation", "preboarding", "contract_signed"}:
                # still employed: HR is told and gets 7 days to export the personnel file
                await _tell_hr(ctx, hire)
                summary["items"].append(
                    {
                        "new_hire_id": hire.id,
                        "status": "scheduled",
                        "erase_after": (ctx.now + timedelta(days=7)).isoformat(),
                    }
                )
                status = "scheduled"
                continue
            not_hired = hire.status in {"withdrawn", "draft", "invited", "offer_accepted"}
            summary["items"].append(await erase_hire(ctx, hire, full=not_hired))
    await bypass(session)
    record = existing or DsrRecord(id=dsr_id, kind=kind, subject_user_id=subject, status=status)
    record.status, record.summary = status, summary
    record.export_file_key = f"core:{export_file_id}" if export_file_id else None
    if existing is None:
        session.add(record)
    await session.flush()
    if status == "completed" and from_core(dsr_id):
        await answer(
            session,
            runtime.platform,
            dsr_id=dsr_id,
            status="completed",
            export_file_id=export_file_id,
        )
    return record


async def _tell_hr(ctx: Ctx, hire: NewHire) -> None:
    if hire.created_by and not hire.created_by.startswith("service:"):
        await notify.send(
            ctx.platform,
            template="erasure_scheduled",
            org_id=ctx.tenant_id,
            user_id=hire.created_by,
            channels=["in_app", "email"],
            data={
                "new_hire_name": hire.name_fa,
                "days": 7,
                "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}",
            },
            key=f"erasure-scheduled:{hire.id}",
        )


async def finish_scheduled_dsr(session: AsyncSession, runtime: Runtime) -> int:
    """Daily: erase the people whose 7-day export window has passed, then report to Core."""
    await bypass(session)
    pending = (
        await session.scalars(select(DsrRecord).where(DsrRecord.status == "scheduled"))
    ).all()
    done = 0
    for record in pending:
        due = [i for i in record.summary.get("items", []) if i.get("status") == "scheduled"]
        if any(runtime.clock().isoformat() < i["erase_after"] for i in due):
            continue
        items = []
        for item in record.summary.get("items", []):
            if item.get("status") != "scheduled":
                items.append(item)
                continue
            await bypass(session)
            hire = await session.get(NewHire, item["new_hire_id"])
            if hire is None:
                continue
            ctx = await tenant_ctx(runtime, session, hire.tenant_id)
            items.append(await erase_hire(ctx, hire, full=False))
        await bypass(session)
        record.summary = {**record.summary, "items": items}
        record.status = "completed"
        if from_core(record.id):
            await answer(session, runtime.platform, dsr_id=record.id, status="completed")
        done += 1
    return done


async def consent_revoked(session: AsyncSession, runtime: Runtime, grant_id: str) -> int:
    """Stop new processing; the signed contract stays under legal hold."""
    await bypass(session)
    hires = (
        await session.scalars(select(NewHire).where(NewHire.consent_grant_id == grant_id))
    ).all()
    for hire in hires:
        ctx = await tenant_ctx(runtime, session, hire.tenant_id)
        hire.consented_at, hire.consent_revoked_at = None, ctx.now
        hire.version += 1
        await session.execute(
            delete(JourneyTimer).where(
                JourneyTimer.new_hire_id == hire.id,
                JourneyTimer.status == "scheduled",
                JourneyTimer.kind.in_(("doc_reminder", "checkin_reminder")),
            )
        )
        ctx.audit("privacy.consent_revoked", hire.id)
    return len(hires)


async def apply_retention(ctx: Ctx) -> dict[str, int]:
    """Daily retention inside one organisation (caps of §10, legal hold respected)."""
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    if row.legal_hold:
        return {"skipped_legal_hold": 1}
    policy = org.section(row, "retention")
    now = ctx.now
    counts = {
        "withdrawn": 0,
        "documents_scheduled": 0,
        "checkin_text": 0,
        "contracts": 0,
        "offers": 0,
        "personal_data": 0,
    }
    for hire in (
        await ctx.session.scalars(select(NewHire).where(NewHire.status == "withdrawn"))
    ).all():
        withdrawn_at = (hire.withdrawal or {}).get("at")
        if withdrawn_at and now - lifecycle.parse_time(withdrawn_at) > timedelta(
            days=int(policy["withdrawn_days"])
        ):
            await erase_hire(ctx, hire, full=True)
            counts["withdrawn"] += 1
    after = timedelta(days=int(policy["after_probation_days"]))
    for hire in (
        await ctx.session.scalars(
            select(NewHire).where(NewHire.status.in_(("confirmed", "not_confirmed", "left")))
        )
    ).all():
        ended = hire.probation_ended_at or hire.onboarding_completed_at or hire.updated_at
        anchor = max(ended, hire.exported_at) if hire.exported_at else ended
        if now - anchor <= after:
            continue
        for doc in (
            await ctx.session.scalars(
                select(Document).where(
                    Document.new_hire_id == hire.id,
                    Document.purge_at.is_(None),
                    Document.purged_at.is_(None),
                )
            )
        ).all():
            doc.purge_at = now
            counts["documents_scheduled"] += 1
        info = await ctx.session.get(PersonalInfo, hire.id)
        bank = await ctx.session.get(BankAccount, hire.id)
        for item in (info, bank):
            if item is not None:
                await ctx.session.delete(item)
                counts["personal_data"] += 1
    text_limit = now - timedelta(days=30 * int(policy["checkin_months"]))
    for checkin in (
        await ctx.session.scalars(
            select(CheckIn).where(
                CheckIn.free_text_cipher.is_not(None), CheckIn.submitted_at < text_limit
            )
        )
    ).all():
        checkin.free_text_cipher = None
        counts["checkin_text"] += 1
    unsigned_limit = now - timedelta(days=int(policy["unsigned_contract_days"]))
    for contract in (
        await ctx.session.scalars(
            select(Contract).where(
                Contract.status.in_(("declined", "voided")), Contract.updated_at < unsigned_limit
            )
        )
    ).all():
        if contract.pdf_file_key:
            await ctx.vault.delete(contract.pdf_file_key)
        await ctx.session.delete(contract)
        counts["contracts"] += 1
    offer_limit = now - timedelta(days=int(policy["declined_offer_days"]))
    result = await ctx.session.execute(
        delete(Offer).where(
            Offer.status.in_(("declined", "expired", "withdrawn")), Offer.updated_at < offer_limit
        )
    )
    counts["offers"] = int(result.rowcount or 0)  # type: ignore[attr-defined]
    counts["documents_purged"] = await records.purge_due(ctx)
    await ctx.session.flush()
    return counts
