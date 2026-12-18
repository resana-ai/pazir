"""Daily: warn HR 30 days before a signatory's authority (``valid_until``) ends; after that date
the signatory can no longer sign (checked at every signature)."""

from datetime import timedelta

from sqlalchemy import select

from pazira_api.jobs import JobContext, for_each_org, run_job
from pazira_api.models import NewHire, Signatory
from pazira_api.services import lifecycle, notify
from pazira_api.services.context import Ctx


async def warn(ctx: Ctx) -> int:
    today = lifecycle.today_of(ctx)
    soon = (
        await ctx.session.scalars(
            select(Signatory).where(
                Signatory.active.is_(True),
                Signatory.valid_until.is_not(None),
                Signatory.valid_until <= today + timedelta(days=30),
                Signatory.expiry_warned_at.is_(None),
            )
        )
    ).all()
    hr = {
        h.created_by
        for h in (await ctx.session.scalars(select(NewHire).limit(200))).all()
        if h.created_by and not h.created_by.startswith("service:")
    }
    for signatory in soon:
        for user_id in sorted(hr):
            await notify.send(
                ctx.platform,
                template="signatory_expiring",
                org_id=ctx.tenant_id,
                user_id=user_id,
                channels=["in_app"],
                data={
                    "deadline": signatory.valid_until.isoformat()
                    if signatory.valid_until
                    else None,
                    "signatory_name": signatory.name,
                },
                key=f"signatory-expiring:{signatory.id}:{user_id}",
            )
        signatory.expiry_warned_at = ctx.now
    return len(soon)


async def job(ctx: JobContext) -> int:
    return await for_each_org(ctx, Signatory, warn)


if __name__ == "__main__":
    run_job("signatory_expiry", job)
