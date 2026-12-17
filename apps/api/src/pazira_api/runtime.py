"""What background work needs outside a request: settings, Core client, vault, rate counter, clock.

The API builds one per app (``app.state``); the journeys worker, the event consumer and the
scheduled jobs build their own with :func:`build_runtime`. :func:`tenant_ctx` turns a system
session into a service context bound to one organisation, acting as Pazira itself.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import cast

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.db import SessionMaker, create_sessionmaker, set_tenant
from pazira_api.platform import Platform
from pazira_api.ratelimit import Counter, MemoryCounter, RedisCounter
from pazira_api.services.context import Ctx
from pazira_api.settings import Settings
from pazira_api.spare import Spare
from pazira_api.storage import Vault, build_vault


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class Runtime:
    settings: Settings
    platform: Platform
    vault: Vault
    counter: Counter
    sessionmaker: SessionMaker
    clock: Callable[[], datetime] = field(default=_utcnow)


def build_counter(settings: Settings) -> Counter:
    if not settings.redis_url:
        return MemoryCounter()
    redis = Redis.from_url(str(settings.redis_url), socket_connect_timeout=2, socket_timeout=2)
    return cast(Counter, Spare(RedisCounter(redis), MemoryCounter()))


def build_runtime(settings: Settings, platform: Platform | None = None) -> Runtime:
    from pazira_api.main import build_platform

    _, sessionmaker = create_sessionmaker(
        str(settings.database_url),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    return Runtime(
        settings=settings,
        platform=platform or build_platform(settings),
        vault=build_vault(settings),
        counter=build_counter(settings),
        sessionmaker=sessionmaker,
    )


async def tenant_ctx(runtime: Runtime, session: AsyncSession, tenant_id: str) -> Ctx:
    """Bind a (system) session to one organisation and act as Pazira inside it."""
    from pazira_api.services.lifecycle import system_ctx

    await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
    await set_tenant(session, tenant_id)
    return system_ctx(
        session=session,
        platform=runtime.platform,
        settings=runtime.settings,
        vault=runtime.vault,
        counter=runtime.counter,
        tenant_id=tenant_id,
        now=runtime.clock(),
        sessionmaker=runtime.sessionmaker,
    )


async def bypass(session: AsyncSession) -> None:
    """Back to cross-organisation reads inside a system session."""
    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
