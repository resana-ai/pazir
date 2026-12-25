"""A revised first day is operational. It cannot amend signatures or move a booked call."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import WorkCalendar, at_tehran, tehran_today
from pazira_api.ids import new_id
from pazira_api.models import AgendaItem, Contract, NewHire, OnboardingTemplate, Task
from pazira_api.models.ops import JourneyTimer
from pazira_api.models.platform import OutboxEvent
from pazira_api.security import Principal

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG = "org_local"


async def schedule(
    app: FastAPI,
    *,
    tenant: str = ORG,
    app_id: str = "app_01234567890123456789012345",
    start: date | None = None,
) -> tuple[str, date, str]:
    hire_id, template_id, task_id = new_id("nh"), new_id("otpl"), new_id("tsk")
    manual_id = new_id("tsk")
    start = start or WorkCalendar().next_working_day(tehran_today() + timedelta(days=20))
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, tenant)
        template = [
            {"id": key, "offset_days": 0, "title_fa": key, "owner_role": "hr"}
            for key in ("prepare", "complete", "manual")
        ]
        session.add(
            OnboardingTemplate(id=template_id, tenant_id=tenant, name="Week one", tasks=template)
        )
        session.add(
            NewHire(
                id=hire_id,
                tenant_id=tenant,
                name_fa="Sara",
                name_search="",
                mobile_cipher="x",
                mobile_key=hire_id,
                mobile_masked="0912***0000",
                position_title="Support",
                start_date=start,
                status="preboarding",
                readiness="ready",
                resana_user_id=hire_id,
                claimed_at=datetime.now(UTC),
                created_by="owner",
                onboarding_template_id=template_id,
                source="kadr",
                source_ref={"product": "kadr", "ref_id": app_id},
                consent_grant_id="grt_transfer",
                consented_at=datetime.now(UTC),
                contract_signed_at=datetime.now(UTC),
            )
        )
        for key in ("prepare", "complete", "manual"):
            session.add(
                Task(
                    id={"prepare": task_id, "manual": manual_id}.get(key, new_id("tsk")),
                    tenant_id=tenant,
                    new_hire_id=hire_id,
                    title_en=key,
                    title_fa=key,
                    template_task_id=key,
                    owner_role="hr",
                    active=True,
                    due_date=start + timedelta(days=2 if key == "manual" else 0),
                    status="completed" if key == "complete" else "pending",
                )
            )
        session.add(
            AgendaItem(
                id=new_id("agd"),
                tenant_id=tenant,
                new_hire_id=hire_id,
                title="Fixed call",
                starts_at=at_tehran(start, 10),
                calendar_event_id="vaght:booked",
            )
        )
        session.add(
            Contract(
                id=new_id("ctr"),
                tenant_id=tenant,
                new_hire_id=hire_id,
                status="completed",
                sha256="d" * 64,
                variables_cipher="x",
                created_by="owner",
                kind="permanent",
                template_version_id="tv_1",
                term_start=start,
                pdf_status="ready",
            )
        )
        session.add(
            JourneyTimer(
                id=new_id("tmr"),
                tenant_id=tenant,
                new_hire_id=hire_id,
                key=f"task_reminder:{manual_id}:+0",
                kind="task_reminder",
                due_at=at_tehran(start, 13),
                attempts=2,
                payload={"task_id": manual_id, "offset": 0},
                status="scheduled",
            )
        )
        for offset in (0, 1):
            session.add(
                JourneyTimer(
                    id=new_id("tmr"),
                    tenant_id=tenant,
                    new_hire_id=hire_id,
                    key=f"task_reminder:{task_id}:{offset:+d}",
                    kind="task_reminder",
                    due_at=at_tehran(start, 9),
                    payload={"task_id": task_id, "offset": offset},
                    status="scheduled" if offset == 0 else "fired",
                )
            )
    return hire_id, start, task_id


async def test_review_postponement_preserves_fixed_work_and_signature(
    app: FastAPI,
    client: AsyncClient,
    now_as: dict[str, Principal],
) -> None:
    hire, start, task = await schedule(app)
    path = f"/v1/new-hires/{hire}/start-date"
    later = start + timedelta(days=7)
    body = {"start_date": later.isoformat()}
    response = await client.post(path, json=body)
    assert response.status_code == 200, response.text
    plan = response.json()
    assert [row["title"] for row in plan["moving"]] == ["prepare"]
    assert [row["title"] for row in plan["fixed_tasks"]] == ["manual"]
    assert plan["completed_count"] == 1
    assert plan["appointments"][0]["conflict"]
    assert plan["signed"][0]["term_start"] == start.isoformat()
    assert plan["reminders_moved"] == 1
    bypass = await client.patch(
        f"/v1/new-hires/{hire}", json=body, headers={"If-Match": response.headers["etag"]}
    )
    assert bypass.status_code == 409
    old = (await client.get(f"/v1/new-hires/{hire}")).json()
    assert old["start_date"] == start.isoformat()
    decision = {**body, "preview_sha256": plan["preview_sha256"]}
    headers = {"If-Match": response.headers["etag"]}
    assert (await client.post(path, json=decision)).status_code == 428
    result = await client.post(path, json=decision, headers=headers)
    assert result.status_code == 200, result.text
    assert result.json()["applied"]
    assert (await client.post(path, json=decision, headers=headers)).status_code == 412
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        tasks = (await session.scalars(select(Task).where(Task.new_hire_id == hire))).all()
        assert {t.title_en: t.due_date for t in tasks} == {
            "prepare": later,
            "complete": start,
            "manual": start + timedelta(days=2),
        }
        [appointment] = (
            await session.scalars(select(AgendaItem).where(AgendaItem.new_hire_id == hire))
        ).all()
        assert appointment.starts_at == at_tehran(start, 10)
        [contract] = (
            await session.scalars(select(Contract).where(Contract.new_hire_id == hire))
        ).all()
        assert contract.term_start == start
        assert contract.sha256 == "d" * 64
        timers = (
            await session.scalars(select(JourneyTimer).where(JourneyTimer.new_hire_id == hire))
        ).all()
        by_key = {item.key: item for item in timers}
        [retry] = [item for item in timers if item.attempts == 2]
        assert retry.due_at == at_tehran(start, 13)
        assert by_key[f"task_reminder:{task}:+0"].due_at == at_tehran(later, 9)
        assert by_key[f"task_reminder:{task}:+1"].status == "fired"
        assert by_key[f"task_reminder:{task}:+1"].due_at == at_tehran(start, 9)
        [notice] = (
            await session.scalars(
                select(OutboxEvent).where(
                    OutboxEvent.key == hire, OutboxEvent.topic == "pazira.new_hire"
                )
            )
        ).all()
        event = json.loads(notice.payload)
        assert event["type"] == "pazira.new_hire.rescheduled"
        assert event["data"]["start_date"] == later.isoformat()
        assert "Sara" not in str(event)
    user = now_as["now"]
    now_as["now"] = replace(user, sub=hire, scopes=user.scopes | {"pazira.portal:read"})
    portal = await client.get("/v1/portal/me")
    assert portal.status_code == 200, portal.text
    assert portal.json()["start_date"] == later.isoformat()


async def test_review_changes_or_unauthorized_actor_prevent_confirmation(
    app: FastAPI,
    client: AsyncClient,
    now_as: dict[str, Principal],
) -> None:
    hire, start, task = await schedule(app)
    path = f"/v1/new-hires/{hire}/start-date"
    body = {"start_date": (start + timedelta(days=7)).isoformat()}
    user = now_as["now"]
    now_as["now"] = replace(user, agent="agent")
    assert (await client.post(path, json=body)).status_code == 403
    now_as["now"] = replace(user, sub="colleague")
    assert (await client.post(path, json=body)).status_code in (403, 404)
    now_as["now"] = user
    response = await client.post(path, json=body)
    assert response.status_code == 200, response.text
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        pending = await session.get_one(Task, task)
        pending.due_date = start + timedelta(days=14)
    decision = {**body, "preview_sha256": response.json()["preview_sha256"]}
    result = await client.post(path, json=decision, headers={"If-Match": response.headers["etag"]})
    assert result.status_code == 409, result.text
    assert (await client.get(f"/v1/new-hires/{hire}")).json()["start_date"] == start.isoformat()
