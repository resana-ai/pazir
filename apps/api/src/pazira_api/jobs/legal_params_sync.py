"""Daily (and on ``core.reference.released``): snapshot the year's labour-law parameters and
official holidays from Core's reference pack; a new revision flags draft contracts for
re-validation. Manual entry in the ops panel is only an emergency fallback."""

from datetime import timedelta

from pazira_api.db import system_session
from pazira_api.jobs import JobContext, run_job
from pazira_api.services import settings as org


async def job(ctx: JobContext) -> int:
    from pazira_api.domain.calendar import tehran_today

    today = tehran_today()
    async with system_session(ctx.sessionmaker) as session:
        current = await org.sync_legal_parameters(session, ctx.platform, today)
        # next year's parameters are published before Nowruz; look ahead a month
        await org.sync_legal_parameters(session, ctx.platform, today + timedelta(days=30))
        added = await org.sync_official_holidays(session, ctx.platform, org.jalali_year(today))
        added += await org.sync_official_holidays(session, ctx.platform, org.jalali_year(today) + 1)
    return added + (1 if current else 0)


if __name__ == "__main__":
    run_job("legal_params_sync", job)
