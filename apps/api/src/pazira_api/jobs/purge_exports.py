"""Hourly: export ZIP and CSV files are deleted 24 hours after they were made."""

from pazira_api.jobs import JobContext, for_each_org, run_job
from pazira_api.models import ExportJob
from pazira_api.services import exports


async def job(ctx: JobContext) -> int:
    return await for_each_org(ctx, ExportJob, exports.purge_expired)


if __name__ == "__main__":
    run_job("purge_exports", job)
