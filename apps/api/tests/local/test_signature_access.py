"""The personal queue in the panel should match the authority checked by the API."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from pazira_api.db import tenant_session
from pazira_api.domain.calendar import tehran_today
from pazira_api.ids import new_id
from pazira_api.models import Signatory
from pazira_api.security import Principal

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG = "org_signature_queue"


async def test_signature_visibility(
    app: FastAPI, client: AsyncClient, act: Any, now_as: dict[str, Principal]
) -> None:
    async def check(allowed: bool) -> None:
        now_as["now"] = replace(now_as["now"], org_id=ORG)
        me = await client.get("/v1/me")
        assert me.status_code == 200
        assert me.json()["can_view_signatures"] is allowed
        queue = await client.get("/v1/signatures/pending")
        assert queue.status_code == (200 if allowed else 403)

    # In this fixture the owner holds all Core relations, the manager only membership.
    now = datetime(2027, 3, 8, 21, tzinfo=UTC)
    app.state.clock = lambda: now
    today = tehran_today(now)
    signer_id = new_id("sgn")
    async with tenant_session(app.state.sessionmaker, "org_unrelated") as db:
        db.add(
            Signatory(
                id=new_id("sgn"),
                tenant_id="org_unrelated",
                user_id="owner",
                name="Other",
                title="Signer",
            )
        )
    await check(False)
    async with tenant_session(app.state.sessionmaker, ORG) as db:
        db.add(
            Signatory(
                id=new_id("sgn"), tenant_id=ORG, user_id="manager", name="Manager", title="Signer"
            )
        )
        db.add(
            Signatory(
                id=signer_id,
                tenant_id=ORG,
                user_id="owner",
                name="Owner",
                title="Signer",
                valid_until=today,
            )
        )
    act("manager")
    await check(False)
    act("owner", agent="assistant")
    await check(False)
    act("owner")
    principal = now_as["now"]
    now_as["now"] = replace(principal, scopes=principal.scopes - {"pazira.contracts:read"})
    await check(False)
    act("owner")
    await check(True)
    now += timedelta(days=1)
    await check(False)
    async with tenant_session(app.state.sessionmaker, ORG) as db:
        signer = await db.get(Signatory, signer_id)
        assert signer is not None
        signer.active = False
        signer.valid_until = None
    await check(False)
