"""Daily: the retention policy of every organisation (withdrawn people after 30 days, documents
and personal data after probation, check-in text after 12 months…) and DSR erasures whose 7-day
export window has passed. Legal hold always wins."""

from sqlalchemy import delete, func

from pazira_api.db import system_session
from pazira_api.jobs import JobContext, for_each_org, run_job
from pazira_api.models import HttpReceipt, NewHire
from pazira_api.services import privacy
from pazira_api.services.context import Ctx


async def _apply(ctx: Ctx) -> int:
    return sum((await privacy.apply_retention(ctx)).values())


async def job(ctx: JobContext) -> int:
    runtime = ctx.runtime
    handled = await for_each_org(ctx, NewHire, _apply, runtime)
    async with system_session(ctx.sessionmaker) as session:
        handled += await privacy.finish_scheduled_dsr(session, runtime)
        removed = await session.execute(
            delete(HttpReceipt).where(HttpReceipt.expires_at <= func.now())
        )
        handled += int(getattr(removed, "rowcount", 0) or 0)
    return handled


if __name__ == "__main__":
    run_job("retention", job)
