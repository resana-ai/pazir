"""Tenant-scoped request sessions, keyset pagination and readiness draining."""

from typing import Annotated, Any

import pytest
from fastapi import APIRouter, Depends, FastAPI
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.db import system_session
from pazira_api.deps import tenant_db
from pazira_api.events.outbox import emit
from pazira_api.models.platform import OutboxEvent
from pazira_api.pagination import paginate

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_request_sessions_are_bound_to_the_active_org(
    app: FastAPI, client: AsyncClient, people: Any
) -> None:
    router = APIRouter()

    @router.get("/v1/_tenant")
    async def tenant(db: Annotated[AsyncSession, Depends(tenant_db)]) -> dict[str, str | None]:
        value = (
            await db.execute(text("SELECT current_setting('app.tenant_id', true)"))
        ).scalar_one()
        return {"tenant": value}

    app.include_router(router)
    assert (await client.get("/v1/_tenant")).json() == {"tenant": people.org("org_test")}


async def test_keyset_pagination_walks_every_row_once(app: FastAPI) -> None:
    async with system_session(app.state.sessionmaker) as session:
        ids = [
            emit(
                session,
                type="pazira.page.created",
                subject=f"pg_{i}",
                data={},
                tenant_id="org_test",
            )
            for i in range(5)
        ]
    seen: list[str] = []
    cursor = None
    async with system_session(app.state.sessionmaker) as session:
        stmt = select(OutboxEvent).where(OutboxEvent.topic == "pazira.page")
        while True:
            rows, cursor = await paginate(
                session,
                stmt,
                created_at=OutboxEvent.created_at,
                id_=OutboxEvent.id,
                limit=2,
                cursor=cursor,
            )
            seen.extend(row.id for row in rows)
            if cursor is None:
                break
    assert sorted(seen) == sorted(ids)
    assert len(seen) == len(set(seen))


async def test_readiness_drains_on_shutdown(app: FastAPI, client: AsyncClient) -> None:
    app.state.shutting_down = True
    response = await client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "draining"}
    app.state.shutting_down = False
