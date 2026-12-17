"""Reactions to Core and partner events (product doc §9 "رویدادها").

Every handler is idempotent twice over: the consumer records each CloudEvent id in
``processed_events``, and each effect is keyed on the business id (a second ``core.hire.recorded``
for the same hire returns the same draft).
"""

from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem
from pazira_api.events.consumer import Handler
from pazira_api.events.privacy_request import request_id as privacy_request_id
from pazira_api.models import AgendaItem, NewHire, OrgSettings, Signatory, Task
from pazira_api.observability import MESSAGES_FAILED
from pazira_api.runtime import Runtime, bypass, tenant_ctx
from pazira_api.services import lifecycle, new_hires, notify, privacy
from pazira_api.services import settings as org
from pazira_api.services.vaght import meeting_times, target_id

log = structlog.get_logger()

TOPICS = [
    "core.dsr",
    "core.user",
    "core.member",
    "core.consent",
    "core.entitlement",
    "core.reference",
    "core.message",
    "core.file",
    "core.document",
    "core.hire",
    "vaght.booking",
]


# --- privacy -------------------------------------------------------------------------------------


# Core's request kinds: ``access`` (a copy of my data) and ``delete``
DSR_KINDS = {"access": "export", "delete": "erase"}


async def on_dsr_requested(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    """Export or erase the person's data in Pazira, then report back to Core (``consent``). The
    subject is their Resana account and the contacts Core verified for them."""
    data = event["data"]
    receipt = privacy_request_id(data)
    if receipt is None:
        return
    kind = DSR_KINDS[data["kind"]]
    subject = data["subject"]
    await privacy.process_dsr(
        session,
        runtime,
        receipt,
        kind,
        user_id=subject.get("user_id"),
        phones=[str(p) for p in subject.get("phones") or []],
    )


async def on_user_deleted(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    data = event["data"]
    await privacy.process_dsr(
        session,
        runtime,
        f"{privacy.ACCOUNT_DELETED}{data['user_id']}",
        "erase",
        user_id=data["user_id"],
    )


async def on_consent_revoked(
    session: AsyncSession, runtime: Runtime, event: dict[str, Any]
) -> None:
    await privacy.consent_revoked(session, runtime, event["data"]["grant_id"])


# --- organisation changes -----------------------------------------------------------------------


async def on_member_removed(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    """Hand the person's open tasks back to HR; warn the owner if they signed or read documents."""
    data = event["data"]
    org_id, user_id = data["org_id"], data["user_id"]
    ctx = await tenant_ctx(runtime, session, org_id)
    tasks = (
        await session.scalars(
            select(Task).where(Task.assignee_user_id == user_id, Task.status == "pending")
        )
    ).all()
    for task in tasks:
        hire = await session.get(NewHire, task.new_hire_id)
        fallback = (
            hire.created_by
            if hire and hire.created_by and not hire.created_by.startswith("service:")
            else None
        )
        task.assignee_user_id, task.unassigned_fallback = fallback, True
        task.version += 1
        if task.active:
            lifecycle.task_assigned_event(ctx, task)
        if fallback:
            await notify.send(
                runtime.platform,
                template="task_reassigned",
                org_id=org_id,
                user_id=fallback,
                channels=["in_app"],
                data={"task_title": task.title_fa, "new_hire_name": hire.name_fa if hire else ""},
                key=f"member-removed:{user_id}:{task.id}",
            )
    await session.execute(
        update(NewHire).where(NewHire.buddy_user_id == user_id).values(buddy_user_id=None)
    )
    settings_row = await session.get(OrgSettings, org_id)
    signatory = (
        await session.scalars(select(Signatory).where(Signatory.user_id == user_id))
    ).first()
    reader = settings_row is not None and user_id in (settings_row.sensitive_readers or [])
    if signatory is not None:
        signatory.active = False
    if reader and settings_row is not None:
        settings_row.sensitive_readers = [u for u in settings_row.sensitive_readers if u != user_id]
    if signatory is not None or reader:
        for member in await runtime.platform.org_members(org_id):
            if member.role == "owner":
                await notify.send(
                    runtime.platform,
                    template="role_holder_left",
                    org_id=org_id,
                    user_id=member.user_id,
                    channels=["in_app", "email"],
                    data={"message": "signatory" if signatory else "sensitive_reader"},
                    key=f"role-holder-left:{org_id}:{user_id}",
                )
    ctx.audit("member.removed", f"user:{user_id}", tasks_reassigned=len(tasks))


async def on_entitlement_changed(
    session: AsyncSession, runtime: Runtime, event: dict[str, Any]
) -> None:
    """Plans are read from Core on each check; nothing is cached, so only log the change."""
    log.info("entitlement_changed", org_id=event["data"].get("org_id"))


async def on_reference_released(
    session: AsyncSession, runtime: Runtime, event: dict[str, Any]
) -> None:
    """A new labour-law reference pack: snapshot it and flag draft contracts for re-validation."""
    await bypass(session)
    today = runtime.clock().date()
    await org.sync_legal_parameters(session, runtime.platform, today)
    await org.sync_official_holidays(session, runtime.platform, org.jalali_year(today))


async def on_message_failed(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    """Core could not deliver an SMS or e-mail of Pazira's. Core's event names the message, never
    its recipient or text, so it is counted and logged for operations; the in-app copy, when the
    message had one, is still in the person's bell."""
    data = event["data"]
    if data.get("product") != "pazira":
        return
    channel, reason = str(data.get("channel") or ""), str(data.get("reason") or "")
    MESSAGES_FAILED.labels(channel, reason).inc()
    log.warning(
        "message_failed",
        message_id=data.get("message_id"),
        kind=data.get("kind"),
        channel=channel,
        reason=reason,
        org_id=data.get("org_id"),
    )


async def on_async_result(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    """``core.file.scanned``, ``core.document.parsed`` and ``core.document.rendered``: Pazira asks
    for these synchronously and retries a queued render from the journeys worker, so the event
    only confirms what is already recorded."""
    log.info("core_async_result", type=event["type"], subject=event.get("subject"))


# --- drafts from the hires other products record in Core ------------------------------------------


async def _tell_people_ops(
    runtime: Runtime, org_id: str, *, template: str, data: dict[str, Any], key: str
) -> None:
    for user_id in {
        m.user_id
        for m in await runtime.platform.org_members(org_id)
        if await runtime.platform.authz_check(
            subject=f"user:{m.user_id}", relation="pazira_people_ops", object=f"org:{org_id}"
        )
    }:
        await notify.send(
            runtime.platform,
            template=template,
            org_id=org_id,
            user_id=user_id,
            channels=["in_app"],
            data=data,
            key=f"{key}:{user_id}",
        )


async def _draft_from_product(
    session: AsyncSession, runtime: Runtime, org_id: str, product: str, ref_id: str
) -> str | None:
    ctx = await tenant_ctx(runtime, session, org_id)
    existing = (
        await session.scalars(
            select(NewHire).where(
                NewHire.source == product, NewHire.source_ref["ref_id"].astext == ref_id
            )
        )
    ).first()
    if existing is not None:
        return existing.id
    data = await runtime.platform.fetch_hire(product=product, ref_id=ref_id, org_id=org_id)
    if not data or not data.get("mobile") or not data.get("name"):
        log.warning("hire_data_unavailable", product=product, ref_id=ref_id)
        # Core answers nothing without the person's agreement; HR still has to know someone starts
        await _tell_people_ops(
            runtime,
            org_id,
            template="hire_without_details",
            data={
                "new_hire_name": str((data or {}).get("name") or ""),
                "message": product,
                "reason": "mobile" if data else "consent",
                "link": f"{str(runtime.settings.web_url).rstrip('/')}/new-hires",
            },
            key=f"hire-without-details:{product}:{ref_id}",
        )
        return None
    kind = data.get("employment_type")
    try:
        async with session.begin_nested():
            hire, _ = await new_hires.create(
                ctx,
                {
                    "name_fa": data["name"],
                    "mobile": data["mobile"],
                    "email": data.get("email"),
                    "position_title": data.get("position_title") or "—",
                    "department": (str(data.get("department") or "")[:120]) or None,
                    "start_date": data.get("start_date") or (ctx.now.date().isoformat()),
                    # only a kind Pazira's contracts know (temporary, permanent, part-time,
                    # probation); HR sets any other when confirming the draft
                    **({"employment_kind": kind} if kind in new_hires.EMPLOYMENT_KINDS else {}),
                },
                source=product,
                source_ref={"product": product, "ref_id": ref_id},
                needs_review=True,
            )
            # Keep the transfer grant revocable before the person claims their portal.
            # It does not establish portal ownership or replace explicit portal consent.
            hire.consent_grant_id = data.get("consent_grant_id")
    except (DomainError, Problem) as exc:
        log.warning("draft_not_created", product=product, ref_id=ref_id, reason=exc.slug)
        return None
    await _tell_people_ops(
        runtime,
        org_id,
        template="draft_from_source",
        data={
            "new_hire_name": hire.name_fa,
            "message": product,
            "link": f"{str(runtime.settings.web_url).rstrip('/')}/drafts",
        },
        key=f"draft:{hire.id}",
    )
    return hire.id


async def on_hire_recorded(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    """``core.hire.recorded``: a hiring product (Kadr, Niroo, Fori, …) recorded someone it hired
    with Core. The event names the record only (``product``, ``ref_id``, ``org_id``, ``user_id``);
    Pazira reads it at Core under the person's grant for Pazira and drafts the new hire for HR to
    confirm. Without that grant, or once the record expired, there is nothing to start from."""
    data = event["data"]
    await _draft_from_product(
        session, runtime, str(data["org_id"]), str(data["product"]), str(data["ref_id"])
    )


# --- Vaght bookings update the first-week agenda -------------------------------------------------


async def on_vaght_booking(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    data = event["data"]
    org_id = str(data["tenant_id"])
    booking_id = str(data["booking_id"])
    ref = data.get("external_ref")
    item_id = target_id(ref)
    if ref is not None and item_id is None:
        return  # a different product's booking
    created = event["type"] == "vaght.booking.created"
    cancelled = event["type"] == "vaght.booking.cancelled"
    if created and not item_id:
        return
    previous_id = data.get("previous_booking_id") if not (created or cancelled) else None
    prior = f"vaght:{previous_id or booking_id}"
    await tenant_ctx(runtime, session, org_id)
    query = select(AgendaItem).where(AgendaItem.tenant_id == org_id)
    if item_id:
        query = query.where(AgendaItem.id == item_id)
    else:
        query = query.where(AgendaItem.calendar_event_id == prior)
    item = (await session.scalars(query.with_for_update())).first()
    if item is None:
        return
    if cancelled:
        if item.calendar_event_id == prior:
            await session.delete(item)
        return
    # Never replace another provider's meeting, or revert a chain to an older booking.
    if item.calendar_event_id is not None and item.calendar_event_id != prior:
        return
    times = await meeting_times(runtime.settings, org_id, item.id, booking_id)
    if times is None:
        return
    new_ref = f"vaght:{booking_id}"
    if item.calendar_event_id == new_ref and (item.starts_at, item.ends_at) == times:
        return
    item.starts_at, item.ends_at = times
    item.calendar_event_id = new_ref
    item.version += 1


HANDLERS: dict[str, Handler] = {
    "core.dsr.requested": on_dsr_requested,
    "core.user.deleted": on_user_deleted,
    "core.consent.revoked": on_consent_revoked,
    "core.member.removed": on_member_removed,
    "core.entitlement.changed": on_entitlement_changed,
    "core.reference.released": on_reference_released,
    "core.message.failed": on_message_failed,
    "core.file.scanned": on_async_result,
    "core.document.parsed": on_async_result,
    "core.document.rendered": on_async_result,
    "core.hire.recorded": on_hire_recorded,
    "vaght.booking.created": on_vaght_booking,
    "vaght.booking.rescheduled": on_vaght_booking,
    "vaght.booking.cancelled": on_vaght_booking,
}
