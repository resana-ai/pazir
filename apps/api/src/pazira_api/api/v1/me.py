from typing import Annotated

from fastapi import APIRouter, Depends, Request

from pazira_api.db import tenant_session
from pazira_api.deps import PlatformDep, get_sessionmaker
from pazira_api.domain.calendar import tehran_today
from pazira_api.idempotency import IdempotentRoute
from pazira_api.schemas.common import Me, OrgOut
from pazira_api.security import Principal, current_principal
from pazira_api.services.context import PRODUCT_RELATIONS, request_clock
from pazira_api.services.settings import valid_signatory

router = APIRouter(tags=["me"], route_class=IdempotentRoute)


@router.get("/me", summary="The calling user, their organisations and their permissions here")
async def get_me(
    request: Request,
    principal: Annotated[Principal, Depends(current_principal)],
    platform: PlatformDep,
) -> Me:
    user = await platform.get_user(principal.sub)
    org_id = principal.org_id or (user.orgs[0].id if user.orgs else None)
    relations = [
        relation
        for relation in PRODUCT_RELATIONS
        if org_id
        and await platform.authz_check(
            subject=principal.subject, relation=relation, object=f"org:{org_id}"
        )
    ]
    # Keep Core roles intact. The personal queue also requires active, unexpired local authority.
    can_view_signatures = False
    if (
        principal.org_id
        and "pazira_signatory" in relations
        and "pazira.contracts:read" in principal.scopes
        and not principal.is_agent
    ):
        async with tenant_session(get_sessionmaker(request), principal.org_id) as session:
            today = tehran_today(request_clock(request))
            can_view_signatures = await valid_signatory(session, principal.sub, today) is not None
    return Me(
        id=user.id,
        name=user.name,
        org_id=org_id,
        orgs=[OrgOut(id=o.id, name=o.name, role=o.role) for o in user.orgs],
        relations=relations,
        scopes=sorted(principal.scopes),
        is_agent=principal.is_agent,
        can_view_signatures=can_view_signatures,
    )
