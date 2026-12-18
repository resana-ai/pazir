"""Stand-alone offers (product doc §3 "آفر مستقل"): only when the offer did not come from Kadr.

Sending is a person's act (agents get ``403 requires-human``); the new hire answers in the portal
and the answer is kept with its evidence (time, device, IP).
"""

import json
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select

from pazira_api.domain.lifecycle import DomainError, ensure
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import NewHire, Offer
from pazira_api.services import lifecycle, new_hires, notify
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx
from pazira_api.services.onboarding import open_gates

PDF_MAX_BYTES = 5 * 1024 * 1024


async def get_offer(ctx: Ctx, offer_id: str, *, for_update: bool = False) -> Offer:
    stmt = select(Offer).where(Offer.id == offer_id)
    if for_update:
        stmt = stmt.with_for_update()
    offer = (await ctx.session.scalars(stmt)).first()
    if offer is None:
        raise Problem(404, "not-found", "Not found")
    return offer


def compensation(ctx: Ctx, offer: Offer) -> dict[str, Any] | None:
    return json.loads(ctx.dec(offer.compensation_cipher)) if offer.compensation_cipher else None


def _summary(hire: NewHire, data: dict[str, Any]) -> dict[str, Any]:
    given = data.get("summary") or {}
    start = given.get("start_date") or hire.start_date
    return {
        "position_title": str(given.get("position_title") or hire.position_title)[:200],
        "start_date": start.isoformat() if isinstance(start, date) else str(start),
        "location": str(given.get("location") or hire.location or "")[:200] or None,
        "employment_kind": str(given.get("employment_kind") or hire.employment_kind),
        "message": (str(given.get("message") or "").strip()[:1000]) or None,
    }


def _compensation(ctx: Ctx, data: dict[str, Any]) -> str | None:
    comp = data.get("compensation")
    if not comp:
        return None
    amount = comp.get("monthly_wage") or {}
    value = int(amount.get("amount", 0)) if isinstance(amount, dict) else int(amount)
    if value < 0:
        raise DomainError(
            "validation-error", "Amounts cannot be negative", 422, field="compensation"
        )
    clean = {
        "monthly_wage": {"amount": value, "currency": "IRR"},
        "notes": (str(comp.get("notes") or "").strip()[:1000]) or None,
    }
    return ctx.enc(json.dumps(clean, ensure_ascii=False))


async def create(ctx: Ctx, hire: NewHire, data: dict[str, Any]) -> Offer:
    ctx.require_hr()
    if new_hires.hired_elsewhere(hire):
        raise DomainError(
            "conflict", f"The offer was accepted in {hire.source}; start from the contract", 409
        )
    if hire.status not in {"draft", "invited"} or hire.needs_review:
        raise DomainError("invalid-transition", "An offer is only possible before acceptance", 409)
    offer = Offer(
        id=new_id("ofr"),
        tenant_id=ctx.tenant_id,
        new_hire_id=hire.id,
        summary=_summary(hire, data),
        compensation_cipher=_compensation(ctx, data),
        conditions=[str(c).strip()[:300] for c in data.get("conditions", []) if str(c).strip()][
            :10
        ],
        status="draft",
        created_by=ctx.actor,
    )
    ctx.session.add(offer)
    await ctx.session.flush()
    ctx.audit("offer.create", offer.id, new_hire_id=hire.id)
    return offer


async def update(ctx: Ctx, offer: Offer, patch: dict[str, Any]) -> Offer:
    ctx.require_hr()
    if offer.status != "draft":
        raise DomainError("invalid-transition", "Only a draft offer can change", 409)
    hire = await lifecycle.get_hire(ctx, offer.new_hire_id)
    if "summary" in patch:
        offer.summary = _summary(hire, {"summary": {**offer.summary, **(patch["summary"] or {})}})
    if "compensation" in patch:
        offer.compensation_cipher = _compensation(ctx, patch)
    if "conditions" in patch:
        conditions = patch["conditions"] or []
        offer.conditions = [str(c).strip()[:300] for c in conditions if str(c).strip()][:10]
    offer.version += 1
    await ctx.session.flush()
    ctx.audit("offer.update", offer.id)
    return offer


async def attach_document(ctx: Ctx, offer: Offer, content: bytes, content_type: str) -> Offer:
    """The company's own offer PDF; scanned by Core ``files`` and stored encrypted."""
    ctx.require_hr()
    if offer.status != "draft":
        raise DomainError("invalid-transition", "Only a draft offer can change", 409)
    if content_type != "application/pdf" or not content.startswith(b"%PDF"):
        raise Problem(415, "file-type-not-allowed", "Only PDF is accepted")
    if len(content) > PDF_MAX_BYTES:
        raise Problem(413, "file-too-large", "File too large", max_bytes=PDF_MAX_BYTES)
    stored = await ctx.platform.upload_file(
        content=content,
        filename=f"{offer.id}.pdf",
        content_type=content_type,
        purpose="pazira.offer",
        org_id=ctx.tenant_id,
    )
    if stored.scan == "infected":
        raise Problem(422, "file-infected", "The file failed the scan")
    key = f"{ctx.tenant_id}/offers/{offer.id}.pdf"
    await ctx.vault.put(ctx.tenant_id, key, content, "application/pdf")
    await ctx.platform.delete_file(stored.file_id)
    offer.document_file_key = key
    offer.version += 1
    await ctx.session.flush()
    ctx.audit("offer.document", offer.id)
    return offer


async def send(ctx: Ctx, offer: Offer, channels: list[str] | None = None) -> dict[str, Any]:
    ctx.human_only()
    ctx.require_hr()
    ensure("offer", offer.status, "sent")
    hire = await lifecycle.get_hire(ctx, offer.new_hire_id, for_update=True)
    if hire.status not in {"draft", "invited"}:
        raise DomainError("invalid-transition", "An offer is only possible before acceptance", 409)
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    days = int(org.section(row, "signing")["offer_expiry_days"])
    offer.status, offer.sent_by, offer.sent_at = "sent", ctx.actor, ctx.now
    offer.expires_at = ctx.now + timedelta(days=days)
    offer.version += 1
    invite = await new_hires.invite(ctx, hire, channels=channels, reason="offer")
    ctx.audit("offer.send", offer.id, new_hire_id=hire.id)
    await ctx.session.flush()
    return {"offer": offer, **invite}


async def withdraw(ctx: Ctx, offer: Offer, reason: str) -> Offer:
    ctx.human_only()
    ctx.require_hr()
    if not reason.strip():
        raise DomainError("reason-required", "A reason is required", 422)
    ensure("offer", offer.status, "withdrawn")
    offer.status = "withdrawn"
    offer.withdraw_reason = reason.strip()[:500]
    offer.version += 1
    hire = await lifecycle.get_hire(ctx, offer.new_hire_id)
    if hire.resana_user_id:
        await notify.send(
            ctx.platform,
            template="offer_withdrawn",
            org_id=ctx.tenant_id,
            user_id=hire.resana_user_id,
            locale=hire.language,
            channels=["in_app", "email"],
            data={
                "company": await org.company_name(ctx.session, ctx.tenant_id),
                "position_title": hire.position_title,
            },
            key=f"offer-withdrawn:{offer.id}",
        )
    await ctx.session.flush()
    ctx.audit("offer.withdraw", offer.id)
    return offer


async def current_offer(ctx: Ctx, hire_id: str) -> Offer | None:
    return (
        await ctx.session.scalars(
            select(Offer)
            .where(Offer.new_hire_id == hire_id, Offer.status != "draft")
            .order_by(Offer.created_at.desc())
            .limit(1)
        )
    ).first()


async def _notify_hr(ctx: Ctx, hire: NewHire, template: str, key: str) -> None:
    recipients = {hire.created_by} if hire.created_by else set()
    for user_id in recipients:
        if user_id and not user_id.startswith("service:"):
            await notify.send(
                ctx.platform,
                template=template,
                org_id=ctx.tenant_id,
                user_id=user_id,
                channels=["in_app", "email"],
                data={
                    "new_hire_name": hire.name_fa,
                    "position_title": hire.position_title,
                    "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}",
                },
                key=key,
            )


def _evidence(ctx: Ctx, action: str) -> dict[str, Any]:
    return {
        "action": action,
        "at": ctx.now.isoformat(),
        "ip": ctx.ip,
        "user_agent": ctx.user_agent,
        "user_id": ctx.actor,
    }


async def accept(ctx: Ctx, hire: NewHire) -> Offer:
    """The new hire accepts in the portal (logged in with the registered mobile)."""
    offer = await current_offer(ctx, hire.id)
    if offer is None or offer.status != "sent":
        raise DomainError("invalid-transition", "There is no open offer", 409)
    if offer.expires_at is not None and offer.expires_at < ctx.now:
        raise DomainError("invalid-transition", "The offer expired", 409)
    offer = await get_offer(ctx, offer.id, for_update=True)
    offer.status, offer.responded_at = "accepted", ctx.now
    offer.evidence = _evidence(ctx, "accept")
    offer.version += 1
    if hire.status == "invited":
        lifecycle.set_status(hire, "offer_accepted", ctx.now)
    ctx.emit(
        "pazira.offer.accepted",
        hire.id,
        {
            "new_hire_id": hire.id,
            "tenant_id": ctx.tenant_id,
            "source_ref": hire.source_ref,
            "resana_user_id": hire.resana_user_id,
            "start_date": hire.start_date.isoformat(),
            "employment_kind": hire.employment_kind,
            "accepted_at": ctx.now.isoformat(),
        },
        key=hire.id,
    )
    await lifecycle.activate_gate(ctx, hire, await open_gates(ctx, hire))
    await _notify_hr(ctx, hire, "offer_accepted", f"offer-accepted:{offer.id}")
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    ctx.audit("offer.accept", offer.id, new_hire_id=hire.id)
    return offer


async def decline(ctx: Ctx, hire: NewHire, reason: str | None) -> Offer:
    offer = await current_offer(ctx, hire.id)
    if offer is None or offer.status != "sent":
        raise DomainError("invalid-transition", "There is no open offer", 409)
    offer = await get_offer(ctx, offer.id, for_update=True)
    offer.status, offer.responded_at = "declined", ctx.now
    offer.decline_reason = (reason or "").strip()[:500] or None
    offer.evidence = _evidence(ctx, "decline")
    offer.version += 1
    await _notify_hr(ctx, hire, "offer_declined", f"offer-declined:{offer.id}")
    await ctx.session.flush()
    ctx.audit("offer.decline", offer.id, new_hire_id=hire.id)
    return offer


async def expire_due(ctx: Ctx) -> int:
    """Hourly job: sent offers past their deadline expire and HR is told."""
    due = (
        await ctx.session.scalars(
            select(Offer)
            .where(Offer.status == "sent", Offer.expires_at < ctx.now)
            .with_for_update(skip_locked=True)
        )
    ).all()
    for offer in due:
        offer.status = "expired"
        offer.version += 1
        hire = await lifecycle.get_hire(ctx, offer.new_hire_id)
        await _notify_hr(ctx, hire, "offer_expired", f"offer-expired:{offer.id}")
        ctx.audit("offer.expire", offer.id)
    await ctx.session.flush()
    return len(due)
