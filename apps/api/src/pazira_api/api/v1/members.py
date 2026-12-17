"""The organisation's people by name, so a manager, a buddy or the IT contact is chosen from a
list and shown as a person: nobody types or reads a user id."""

from fastapi import APIRouter

from pazira_api.api.v1._shared import NewHiresRead
from pazira_api.idempotency import IdempotentRoute
from pazira_api.schemas.people import MemberList, MemberOut
from pazira_api.services.hiring_directory import Colleague, eligible_colleagues

router = APIRouter(tags=["members"], route_class=IdempotentRoute)


@router.get(
    "/members",
    summary="People of the organisation by name, for choosing a manager, a buddy or the IT contact",
)
async def list_members(ctx: NewHiresRead) -> MemberList:
    members = await ctx.platform.org_members(ctx.tenant_id)
    items = [
        MemberOut(
            user_id=member.user_id,
            name=member.name,
            role=member.role,
            department=member.department,
            title=member.title,
        )
        for member in members
    ]
    return MemberList(items=sorted(items, key=lambda item: (item.name.casefold(), item.user_id)))


@router.get(
    "/members/hiring", summary="Eligible managers and buddies with department and employee code"
)
async def hiring_options(ctx: NewHiresRead) -> list[Colleague]:
    ctx.human_only()
    ctx.require_hr()
    peers = await eligible_colleagues(ctx)
    return sorted(
        peers.values(), key=lambda item: (item.name.casefold(), item.department or "", item.user_id)
    )
