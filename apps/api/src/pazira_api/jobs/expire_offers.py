"""Hourly: sent offers past their deadline expire and HR is told (product doc §4)."""

from pazira_api.jobs import JobContext, for_each_org, run_job
from pazira_api.models import Offer
from pazira_api.services import offers


async def job(ctx: JobContext) -> int:
    return await for_each_org(ctx, Offer, offers.expire_due)


if __name__ == "__main__":
    run_job("expire_offers", job)
