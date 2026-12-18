"""Daily 02:00: report yesterday's billable new hires (offer or contract sent) to Core billing,
once per organisation and day (product doc §12)."""

from datetime import UTC, datetime, time, timedelta

from sqlalchemy import func, select

from pazira_api.domain.calendar import TEHRAN
from pazira_api.jobs import JobContext, for_each_org, run_job
from pazira_api.models import NewHire, UsageReport
from pazira_api.services import lifecycle
from pazira_api.services.context import Ctx


async def report(ctx: Ctx) -> int:
    day = lifecycle.today_of(ctx) - timedelta(days=1)
    start = datetime.combine(day, time(0), TEHRAN).astimezone(UTC)
    report_id = f"{ctx.tenant_id}:new_hire:{day.isoformat()}"
    if await ctx.session.get(UsageReport, report_id) is not None:
        return 0
    quantity = int(
        await ctx.session.scalar(
            select(func.count())
            .select_from(NewHire)
            .where(NewHire.invited_at >= start, NewHire.invited_at < start + timedelta(days=1))
        )
        or 0
    )
    if quantity:
        await ctx.platform.report_usage(
            org_id=ctx.tenant_id, metric="new_hire", quantity=quantity, idempotency_key=report_id
        )
    ctx.session.add(
        UsageReport(
            id=report_id, tenant_id=ctx.tenant_id, day=day, metric="new_hire", quantity=quantity
        )
    )
    return 1


async def job(ctx: JobContext) -> int:
    return await for_each_org(ctx, NewHire, report)


if __name__ == "__main__":
    run_job("usage_report", job)
