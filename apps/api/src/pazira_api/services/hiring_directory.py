"""Eligible colleagues for onboarding. Core membership remains authoritative."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on

from pazira_api.models import NewHire
from pazira_api.schemas.people import MemberOut
from pazira_api.services.context import Ctx
from pazira_api.services.lifecycle import today_of


class Colleague(MemberOut):
    employee_code: str | None = None


async def eligible_colleagues(ctx: Ctx) -> dict[str, Colleague]:
    members = await ctx.platform.org_members(ctx.tenant_id)
    # The platform adapter has already excluded disabled and invited identities.
    # Restrict employee details to their latest claimed record in this tenant.
    ids = [m.user_id for m in members]
    if not ids:
        return {}
    latest = await ctx.session.execute(
        select(
            NewHire.resana_user_id,
            NewHire.status,
            NewHire.start_date,
            NewHire.position_title,
            NewHire.department,
            NewHire.employee_code,
        )
        .where(NewHire.tenant_id == ctx.tenant_id, NewHire.resana_user_id.in_(ids))
        .ext(distinct_on(NewHire.resana_user_id))
        .order_by(NewHire.resana_user_id, NewHire.created_at.desc(), NewHire.id.desc())
    )
    by_user = {record.resana_user_id: record for record in latest}
    today = today_of(ctx)
    people: dict[str, Colleague] = {}
    for member in members:
        row = by_user.get(member.user_id)
        if row and (
            row.status not in {"confirmed", "probation", "onboarding"} or row.start_date > today
        ):
            continue
        people[member.user_id] = Colleague(
            user_id=member.user_id,
            name=member.name,
            role=member.role,
            title=(row.position_title if row else None) or member.title,
            department=(row.department if row else None) or member.department,
            employee_code=row.employee_code if row else None,
        )
    return people
