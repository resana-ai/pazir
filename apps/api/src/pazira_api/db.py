"""Async SQLAlchemy 2.1 + PostgreSQL Row-Level Security on ``tenant_id`` (handbook §6.6).

Every tenant table has ``ENABLE``/``FORCE ROW LEVEL SECURITY`` with a policy on ``app.tenant_id``;
request sessions run ``SET LOCAL app.tenant_id``. Cross-tenant system work (relay, consumers, jobs,
public token lookups) opts in explicitly with :func:`system_session`.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, String, event, func, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

type SessionMaker = async_sessionmaker[AsyncSession]


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


def utcnow() -> datetime:
    return datetime.now(UTC)


class TenantMixin:
    """Row belongs to one organisation; RLS enforces it in PostgreSQL."""

    tenant_id: Mapped[str] = mapped_column(String(40), index=True)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), default=utcnow, onupdate=utcnow
    )


class VersionMixin:
    """Optimistic concurrency: the ETag is the version; PATCH/PUT need ``If-Match`` (README §7).

    Repositories lock the row (``SELECT … FOR UPDATE``), compare ``If-Match`` and bump the version
    in the same transaction, so two editors can never both win.
    """

    version: Mapped[int] = mapped_column(default=1, server_default="1")


@event.listens_for(Base, "init", propagate=True)
def _start_at_version_one(target: Any, args: Any, kwargs: dict[str, Any]) -> None:
    """A new row is version 1 as soon as it is built, so a service can bump it before flush."""
    if isinstance(target, VersionMixin) and kwargs.get("version") is None:
        # Let the constructor assign it after SQLAlchemy has configured the mapper.
        kwargs["version"] = 1


def create_sessionmaker(
    url: str, *, pool_size: int = 10, max_overflow: int = 5
) -> tuple[AsyncEngine, SessionMaker]:
    engine = create_async_engine(
        url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
    )
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def set_tenant(session: AsyncSession, tenant_id: str) -> None:
    await session.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_id})


@asynccontextmanager
async def tenant_session(sessionmaker: SessionMaker, tenant_id: str) -> AsyncIterator[AsyncSession]:
    """One transaction scoped to a tenant: committed on success, rolled back on error."""
    async with sessionmaker() as session, session.begin():
        await set_tenant(session, tenant_id)
        yield session


@asynccontextmanager
async def system_session(sessionmaker: SessionMaker) -> AsyncIterator[AsyncSession]:
    """Cross-tenant transaction for system work; every use must be justified in code review."""
    async with sessionmaker() as session, session.begin():
        await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
        yield session


async def one_at_a_time(session: AsyncSession, what: str) -> None:
    """Let one transaction at a time use ``what`` up: a limit is counted and taken in one step,
    so two requests at the same moment cannot both take the last place."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:what, 0))"), {"what": what}
    )
