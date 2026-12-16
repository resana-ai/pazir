"""Scheduled jobs: one module per row of the product doc's "background jobs" table.

Each runs as ``python -m pazira_api.jobs.<name>`` from a Kubernetes CronJob
(``concurrencyPolicy: Forbid``, ``timeZone: Asia/Tehran``) and must be idempotent: a rerun after a
crash changes nothing twice.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import anyio
import structlog
from sqlalchemy import select

from pazira_api.db import SessionMaker, create_sessionmaker, system_session
from pazira_api.platform import Platform
from pazira_api.runtime import Runtime, build_counter, tenant_ctx
from pazira_api.services.context import Ctx
from pazira_api.settings import Settings, get_settings
from pazira_api.storage import build_vault
from pazira_common.logs import configure_logging


@dataclass
class JobContext:
    settings: Settings
    sessionmaker: SessionMaker
    platform: Platform

    @property
    def runtime(self) -> Runtime:
        return Runtime(
            settings=self.settings,
            platform=self.platform,
            vault=build_vault(self.settings),
            counter=build_counter(self.settings),
            sessionmaker=self.sessionmaker,
        )


async def for_each_org(
    job: JobContext,
    model: Any,
    work: Callable[[Ctx], Awaitable[int]],
    runtime: Runtime | None = None,
) -> int:
    """Find the organisations with rows in ``model`` (one system read), then run ``work`` inside
    each organisation in its own transaction, so one organisation's failure stops only itself."""
    runtime = runtime or job.runtime
    async with system_session(job.sessionmaker) as session:
        tenants = list((await session.scalars(select(model.tenant_id).distinct())).all())
    total = 0
    log = structlog.get_logger()
    for tenant in tenants:
        if tenant is None:
            continue
        try:
            async with job.sessionmaker() as session, session.begin():
                ctx = await tenant_ctx(runtime, session, tenant)
                total += await work(ctx)
        except Exception:
            log.exception("job_failed_for_org", org_id=tenant)
    return total


def run_job(name: str, job: Callable[[JobContext], Awaitable[int]]) -> None:
    """Run a job to completion; logs how many items it handled."""

    async def _main() -> None:
        from pazira_api.main import build_platform

        settings = get_settings()
        configure_logging(settings.log_level)
        log = structlog.get_logger().bind(job=name)
        engine, sessionmaker = create_sessionmaker(
            str(settings.database_url),
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
        )
        platform = build_platform(settings)
        try:
            handled = await job(JobContext(settings, sessionmaker, platform))
            log.info("job_finished", handled=handled)
        finally:
            await platform.aclose()
            await engine.dispose()

    anyio.run(_main)
