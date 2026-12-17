"""Resana operations (product doc §6 "منبع: سرویس و عملیات"): workflow metadata, never personal
data or encrypted fields. Every call needs a ticket and is written to ``audit``; changes to legal
parameters and legal hold need two approvers from the legal team."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.db import system_session
from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem
from pazira_api.events.outbox import audit
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import DsrRecord, LegalParameterSet, NewHire
from pazira_api.runtime import Runtime, bypass, tenant_ctx
from pazira_api.schemas.people import JourneyState, LegalHoldIn, LegalParamsIn
from pazira_api.security import Principal, current_principal
from pazira_api.services import journeys
from pazira_api.services import settings as org
from pazira_api.services.lifecycle import system_ctx

router = APIRouter(prefix="/ops", tags=["ops"], route_class=IdempotentRoute)
Ticket = Annotated[str, Header(alias="X-Ops-Ticket", min_length=3, max_length=80)]


def _require_ops(principal: Principal, write: bool) -> None:
    scope = "pazira.ops:write" if write else "pazira.ops:read"
    if scope not in principal.scopes or principal.is_agent:
        raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)


async def ops_session(request: Request) -> AsyncIterator[tuple[Runtime, AsyncSession]]:
    state = request.app.state
    runtime: Runtime = state.runtime
    async with system_session(state.sessionmaker) as session:
        yield runtime, session


OpsSession = Annotated[tuple[Runtime, AsyncSession], Depends(ops_session)]
Caller = Annotated[Principal, Depends(current_principal)]


@router.get("/journeys/{new_hire_id}", summary="Workflow and timers of one new hire (metadata)")
async def journey(
    new_hire_id: str, caller: Caller, ops: OpsSession, ticket: Ticket
) -> JourneyState:
    _require_ops(caller, write=False)
    runtime, session = ops
    hire = await session.get(NewHire, new_hire_id)
    if hire is None:
        return JourneyState(new_hire_id=new_hire_id, found=False)
    ctx = await tenant_ctx(runtime, session, hire.tenant_id)
    audit(
        session,
        tenant_id=hire.tenant_id,
        actor=caller.sub,
        action="ops.journey_view",
        target=new_hire_id,
        details={"ticket": ticket},
    )
    return JourneyState.model_validate(await journeys.journey_state(ctx, new_hire_id))


@router.post(
    "/journeys/{new_hire_id}/repair",
    summary="Re-plan timers and re-create missing tasks, idempotently",
)
async def repair(
    new_hire_id: str, caller: Caller, ops: OpsSession, ticket: Ticket
) -> dict[str, int]:
    _require_ops(caller, write=True)
    runtime, session = ops
    hire = await session.get(NewHire, new_hire_id)
    if hire is None:
        raise Problem(404, "not-found", "Not found")
    ctx = await tenant_ctx(runtime, session, hire.tenant_id)
    result = await journeys.repair(ctx, new_hire_id)
    audit(
        session,
        tenant_id=hire.tenant_id,
        actor=caller.sub,
        action="ops.journey_repair",
        target=new_hire_id,
        details={"ticket": ticket},
    )
    return result


@router.get("/legal-parameters/sync", summary="Reference-pack sync status")
async def sync_status(caller: Caller, ops: OpsSession) -> dict[str, object]:
    _require_ops(caller, write=False)
    _, session = ops
    rows = (
        await session.scalars(
            select(LegalParameterSet)
            .order_by(LegalParameterSet.year.desc(), LegalParameterSet.revision.desc())
            .limit(10)
        )
    ).all()
    return {
        "sets": [
            {
                "id": r.id,
                "year": r.year,
                "revision": r.revision,
                "active": r.active,
                "source_ref": r.source_ref,
                "effective_from": r.effective_from.isoformat(),
                "entered_by": r.entered_by,
            }
            for r in rows
        ]
    }


@router.put(
    "/legal-parameters/{year}",
    summary="Emergency manual entry until Core's endpoint is ready (two legal approvers)",
)
async def put_parameters(
    year: Annotated[int, Path(ge=1300, le=1500, description="Jalali year")],
    body: LegalParamsIn,
    caller: Caller,
    ops: OpsSession,
    ticket: Ticket,
) -> dict[str, object]:
    _require_ops(caller, write=True)
    if len(set(body.approved_by)) != 2 or caller.sub in body.approved_by:
        raise DomainError("validation-error", "Two other approvers from the legal team", 422)
    _, session = ops
    current = (
        await session.scalars(
            select(LegalParameterSet)
            .where(LegalParameterSet.year == year)
            .order_by(LegalParameterSet.revision.desc())
        )
    ).first()
    revision = (current.revision + 1) if current else 1
    if current is not None:
        current.active = False
    row = LegalParameterSet(
        id=f"lps_{year}_v{revision}",
        year=year,
        revision=revision,
        values=body.values,
        source_ref=f"manual:{body.source_ref}",
        entered_by=caller.sub,
        reviewed_by=",".join(body.approved_by),
        effective_from=body.effective_from,
        active=True,
    )
    session.add(row)
    audit(
        session,
        tenant_id=None,
        actor=caller.sub,
        action="ops.legal_parameters",
        target=row.id,
        details={"ticket": ticket, "approved_by": body.approved_by},
    )
    return {"id": row.id, "revision": revision}


@router.post(
    "/tenants/{tenant_id}/legal-hold",
    summary="Apply or lift a legal hold by legal order (two approvers)",
)
async def legal_hold(
    tenant_id: str, body: LegalHoldIn, caller: Caller, ops: OpsSession, ticket: Ticket
) -> dict[str, object]:
    _require_ops(caller, write=True)
    if len(set(body.approved_by)) != 2 or caller.sub in body.approved_by:
        raise DomainError("validation-error", "Two other approvers from the legal team", 422)
    runtime, session = ops
    ctx = await tenant_ctx(runtime, session, tenant_id)
    row = await org.org_settings(ctx.session, tenant_id)
    row.legal_hold, row.legal_hold_by = body.active, caller.sub
    row.version += 1
    system_ctx(ctx).audit(
        "ops.legal_hold",
        f"org:{tenant_id}",
        active=body.active,
        ticket=ticket,
        approved_by=body.approved_by,
    )
    await bypass(ctx.session)
    return {"tenant_id": tenant_id, "legal_hold": body.active}


@router.get("/dsr/{dsr_id}", summary="How Pazira handled a data subject request")
async def dsr_status(dsr_id: str, caller: Caller, ops: OpsSession) -> dict[str, object]:
    _require_ops(caller, write=False)
    _, session = ops
    record = await session.get(DsrRecord, dsr_id)
    if record is None:
        raise Problem(404, "not-found", "Not found")
    return {
        "id": record.id,
        "kind": record.kind,
        "status": record.status,
        "summary": record.summary,
        "updated_at": record.updated_at.isoformat(),
    }
