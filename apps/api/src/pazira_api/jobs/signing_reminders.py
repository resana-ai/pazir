"""Hourly: reminders 24 and 72 hours after a contract was sent; a passed signing deadline only
tells HR — a contract is never voided automatically (product doc §4)."""

from pazira_api.jobs import JobContext, for_each_org, run_job
from pazira_api.models import Contract
from pazira_api.services import contracts


async def job(ctx: JobContext) -> int:
    return await for_each_org(ctx, Contract, contracts.signing_reminders)


if __name__ == "__main__":
    run_job("signing_reminders", job)
