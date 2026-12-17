"""Hire events of the hiring products themselves (``kadr.candidate.hired``,
``niroo.candidate.status_changed``, ``fori.candidate.hired``), for deployments that still run on
the previous Core.

On Resana Core v2 a hiring product records its hire with ``PUT /hires/{ref_id}`` and Core announces
``core.hire.recorded``, the one onboarding trigger (ADR 0017). These handlers exist for the
previous Core, where each hiring product published its own event and Core's product gateway had the
hire. They are off unless ``PAZIRA_LEGACY_HIRE_EVENTS`` is set (ADR 0019), and then they draft the
new hire exactly as ``core.hire.recorded`` does: the organisation comes from the CloudEvents
``tenantid`` extension, which every Resana producer sets, or from ``tenant_id``/``org_id`` of older
payloads.
"""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.events.consumer import Handler
from pazira_api.events.handlers import _draft_from_product
from pazira_api.runtime import Runtime

TOPICS = ["kadr.candidate", "niroo.candidate", "fori.candidate"]


def event_tenant(event: dict[str, Any]) -> str | None:
    data = event.get("data") or {}
    value = event.get("tenantid") or data.get("tenant_id") or data.get("org_id")
    return str(value) if value else None


async def on_kadr_hired(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    data, tenant_id = event["data"], event_tenant(event)
    if tenant_id and data.get("application_id"):
        await _draft_from_product(session, runtime, tenant_id, "kadr", str(data["application_id"]))


async def on_niroo_status(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    data, tenant_id = event["data"], event_tenant(event)
    if data.get("to") != "hired" or not tenant_id:
        return
    await _draft_from_product(
        session,
        runtime,
        tenant_id,
        "niroo",
        str(data.get("candidate_id") or data.get("ref_id")),
    )


async def on_fori_hired(session: AsyncSession, runtime: Runtime, event: dict[str, Any]) -> None:
    """Fori hires arrive in batches; each becomes a draft in HR's confirmation queue."""
    data, tenant_id = event["data"], event_tenant(event)
    if not tenant_id:
        return
    refs = data.get("candidate_ids") or [data.get("application_id") or data.get("candidate_id")]
    for ref in refs:
        if ref:
            await _draft_from_product(session, runtime, tenant_id, "fori", str(ref))


HANDLERS: dict[str, Handler] = {
    "kadr.candidate.hired": on_kadr_hired,
    "niroo.candidate.status_changed": on_niroo_status,
    "fori.candidate.hired": on_fori_hired,
}
