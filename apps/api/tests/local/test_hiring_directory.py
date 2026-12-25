"""Real PostgreSQL tests of the scoped HR picker and personal tasks."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import tehran_today
from pazira_api.ids import new_id
from pazira_api.models import NewHire, Task
from pazira_api.platform.models import OrgMember
from pazira_api.security import Principal

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def team_of_200(app: FastAPI, core: Any) -> None:
    peers = [
        OrgMember(
            user_id=f"usr_{i}",
            name="رضا بهرامی" if i in (32, 113) else f"کارمند {i}",
            role="member",
            email=f"member{i}@example.org",
        )
        for i in range(200)
    ]

    async def members(org_id: str) -> list[OrgMember]:
        assert org_id == "org_local"
        return peers

    core.org_members = members
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, "org_local")
        for i, person in enumerate(peers):
            session.add(
                NewHire(
                    id=new_id("nh"),
                    tenant_id="org_local",
                    resana_user_id=person.user_id,
                    name_fa=person.name,
                    name_search="",
                    mobile_cipher="x",
                    mobile_key=f"picker-{i}",
                    mobile_masked="***",
                    employee_code=f"PAY-{i:03d}",
                    position_title="مدیر",
                    department="پژوهش" if i == 32 else "فروش",
                    start_date=tehran_today() - timedelta(days=60),
                    status={197: "withdrawn", 198: "left", 199: "invited"}.get(i, "confirmed"),
                )
            )


async def test_directory(client: AsyncClient, app: FastAPI, act: Any, core: Any) -> None:
    await team_of_200(app, core)
    response = await client.get("/v1/members/hiring")
    assert response.status_code == 200, response.text[:150]
    rows = response.json()
    assert len(rows) == 197
    assert "@" not in response.text
    assert {item["employee_code"] for item in rows if item["name"] == "رضا بهرامی"} == {
        "PAY-032",
        "PAY-113",
    }
    base = {
        "name_fa": "نیروی آزمایشی",
        "mobile": "09127000001",
        "position_title": "تحلیلگر",
        "start_date": str(tehran_today() + timedelta(days=14)),
    }
    for who in ("usr_197", "usr_198", "usr_199", "outsider"):
        r = await client.post("/v1/new-hires", json={**base, "manager_user_id": who})
        assert r.status_code == 422
    added = await client.post(
        "/v1/new-hires", json={**base, "manager_user_id": "usr_32", "buddy_user_id": "usr_113"}
    )
    assert added.status_code == 201, added.text[:140]
    act("manager")
    assert (await client.get("/v1/members/hiring")).status_code == 403
    assert "PAY-" not in (await client.get("/v1/members")).text
    act(agent="copilot")
    assert (await client.get("/v1/members/hiring")).status_code == 403


async def test_personal_tasks(
    client: AsyncClient, app: FastAPI, now_as: dict[str, Principal]
) -> None:
    hire_id = new_id("nh")
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, "org_local")
        session.add(
            NewHire(
                id=hire_id,
                tenant_id="org_local",
                resana_user_id="portal-member",
                name_fa="شخص نمونه",
                name_search="",
                mobile_cipher="x",
                mobile_key="portal-hire",
                mobile_masked="***",
                position_title="Software",
                start_date=tehran_today() + timedelta(days=7),
                claimed_at=datetime.now(UTC),
                consented_at=datetime.now(UTC),
                status="invited",
            )
        )
        keys = []
        for who, state, active in [
            ("portal-member", "pending", True),
            ("owner", "pending", True),
            ("portal-member", "pending", False),
            ("portal-member", "cancelled", True),
            ("portal-member", "skipped", True),
        ]:
            key = new_id("tsk")
            keys.append(key)
            session.add(
                Task(
                    id=key,
                    new_hire_id=hire_id,
                    tenant_id="org_local",
                    owner_role="new_hire",
                    title_fa="کار",
                    title_en="Task",
                    assignee_user_id=who,
                    active=active,
                    status=state,
                )
            )
    now_as["now"] = Principal(
        sub="portal-member",
        scopes=frozenset({"pazira.portal:read", "pazira.portal:write"}),
        org_id="org_local",
        token="local",
    )
    path = "/v1/portal/tasks"
    assert [v["id"] for v in (await client.get(path)).json()["items"]] == [keys[0]]
    for hidden in keys[1:]:
        response = await client.patch(path + "/" + hidden, json={"status": "pending"})
        assert response.status_code == 404
    response = await client.patch(path + "/" + keys[0], json={"status": "done"})
    assert response.status_code == 200
    assert response.json()["status"] == "done"


async def test_newer_unclaimed_record_cannot_replace_a_claimed_portal(
    client: AsyncClient, app: FastAPI, now_as: dict[str, Principal]
) -> None:
    actor = "returning-worker"
    now_as["now"] = Principal(
        sub=actor,
        scopes=frozenset({"pazira.portal:read"}),
        org_id="org_local",
        token="local",
    )
    pending_id, active_id = new_id("nh"), new_id("nh")
    now = datetime.now(UTC)

    async def record(key: str, org: str, *, claimed: bool) -> None:
        async with app.state.sessionmaker() as session, session.begin():
            await set_tenant(session, org)
            session.add(
                NewHire(
                    id=key,
                    tenant_id=org,
                    resana_user_id=actor,
                    name_fa="Confidential pre-claim" if not claimed else "Existing employee",
                    name_search="",
                    mobile_cipher="x",
                    mobile_key=key,
                    mobile_masked="***",
                    position_title="Engineer",
                    start_date=tehran_today() + timedelta(days=7),
                    claimed_at=now if claimed else None,
                    created_at=now - timedelta(days=2) if claimed else now,
                    status="invited",
                )
            )

    await record(pending_id, "new_employer", claimed=False)
    first = await client.get("/v1/portal/me")
    assert first.status_code == 404
    assert "Confidential" not in first.text
    await record(active_id, "org_local", claimed=True)
    current = await client.get("/v1/portal/me")
    assert current.status_code == 200
    assert current.json()["new_hire_id"] == active_id
    assert "Confidential" not in current.text
