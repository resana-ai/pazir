"""Daily 03:00: delete document files whose ``purge_at`` has passed; only "reviewed, when, by
whom" remains (product doc §3 "پاک‌سازی")."""

from pazira_api.jobs import JobContext, for_each_org, run_job
from pazira_api.models import Document
from pazira_api.services import records


async def job(ctx: JobContext) -> int:
    return await for_each_org(ctx, Document, records.purge_due)


if __name__ == "__main__":
    run_job("purge_documents", job)
