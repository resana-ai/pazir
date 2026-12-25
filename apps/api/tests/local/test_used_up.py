"""The last place of a plan, asked for twice at the same moment, is given once."""

import asyncio
import secrets
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import func, select

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import WorkCalendar, tehran_today
from pazira_api.models.people import NewHire
from pazira_api.platform.models import Entitlements

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG = "org_local"


async def invited(app: FastAPI) -> int:
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        counted = select(func.count()).select_from(NewHire).where(NewHire.invited_at.is_not(None))
        return int(await session.scalar(counted) or 0)


async def test_the_last_new_hire_of_the_plan_is_given_once(
    client: AsyncClient, app: FastAPI, core: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    used = await invited(app)

    async def plan(_: str) -> Entitlements:
        return Entitlements(plan="pazira-free", limits={"new_hires_per_month": used + 1})

    monkeypatch.setattr(core, "entitlements", plan)
    start = WorkCalendar.of([]).next_working_day(tehran_today() + timedelta(days=12))
    hires = []
    for name in ("نیلوفر رضایی", "امیر صادقی"):
        made = await client.post(
            "/v1/new-hires",
            json={
                "name_fa": name,
                "mobile": f"0912{secrets.randbelow(10**7):07d}",
                "position_title": "حسابدار",
                "start_date": start.isoformat(),
                "employment_kind": "temporary",
            },
        )
        assert made.status_code == 201, made.text
        hires.append(made.json()["id"])
    both = await asyncio.gather(
        *(client.post(f"/v1/new-hires/{hire}/invite", json={}) for hire in hires)
    )
    assert sorted(r.is_success for r in both) == [False, True], [r.text for r in both]
    refused = next(r for r in both if not r.is_success)
    assert refused.status_code == 403
    assert refused.json()["limit"] == "new_hires_per_month"
    assert await invited(app) == used + 1
