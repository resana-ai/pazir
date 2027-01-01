"""A revised first day is operational. It cannot amend signatures or move a booked call."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import anyio
import pytest
from alembic import command
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import WorkCalendar, at_tehran, tehran_today
from pazira_api.ids import new_id
from pazira_api.migrate import config
from pazira_api.models import AgendaItem, Contract, NewHire, OnboardingTemplate, Task
from pazira_api.models.ops import JourneyTimer
from pazira_api.models.platform import OutboxEvent
from pazira_api.security import Principal
from pazira_api.services.start_dates import StartReview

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


async def move_day(client: AsyncClient, hire: str, day: date) -> StartReview:
    path = f"/v1/new-hires/{hire}/start-date"
    body = {"start_date": day.isoformat()}
    preview = await client.post(path, json=body)
    assert preview.status_code == 200, preview.text
    review = StartReview.model_validate(preview.json())
    saved = await client.post(
        path,
        json={**body, "preview_sha256": review.preview_sha256},
        headers={"If-Match": preview.headers["etag"]},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["applied"]
    return review


async def test_review_counts_actual_done_tasks(app: FastAPI, client: AsyncClient) -> None:
    hire, start, task = await schedule(app)
    done = await client.patch(f"/v1/tasks/{task}", json={"status": "done"})
    assert done.status_code == 200, done.text
    review = await move_day(client, hire, start + timedelta(days=7))
    assert review.completed_count == 2
    assert not review.moving


@pytest.mark.parametrize("clear", [False, True])
async def test_deadline_override_survives_matching_then_different_first_day(
    app: FastAPI, client: AsyncClient, clear: bool
) -> None:
    hire, start, task = await schedule(app)
    first = start + timedelta(days=7)
    fixed = None if clear else first
    path = f"/v1/tasks/{task}"
    edit = await client.patch(path, json={"due_date": fixed.isoformat() if fixed else None})
    assert edit.status_code == 200, edit.text
    assert edit.json()["source"] == "template"
    for new_day in (first, first + timedelta(days=7)):
        review = await move_day(client, hire, new_day)
        assert [item.due_date for item in review.fixed_tasks if item.id == task] == [fixed]
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        saved = await session.get_one(Task, task)
        assert saved.due_date == fixed
        assert saved.template_task_id == "prepare"
        assert saved.source == "template"
        timers = (
            await session.scalars(select(JourneyTimer).where(JourneyTimer.new_hire_id == hire))
        ).all()
        pending = {
            t.key: t.due_at
            for t in timers
            if t.payload.get("task_id") == task and t.status == "scheduled"
        }
        if fixed:
            assert pending[f"task_reminder:{task}:+0"] == at_tehran(fixed, 9)
        else:
            assert not pending
        [fired] = [t for t in timers if t.status == "fired"]
        assert fired.due_at == at_tehran(start, 9)


async def test_changed_deadlines_move_existing_reminders_not_fired_or_retry_timers(
    app: FastAPI, client: AsyncClient
) -> None:
    hire, start, task = await schedule(app)
    for offset in (7, 14):
        due = start + timedelta(days=offset)
        edit = await client.patch(f"/v1/tasks/{task}", json={"due_date": due.isoformat()})
        assert edit.status_code == 200, edit.text
        async with app.state.sessionmaker() as session, session.begin():
            await set_tenant(session, ORG)
            timers = (
                await session.scalars(select(JourneyTimer).where(JourneyTimer.new_hire_id == hire))
            ).all()
            by_key = {row.key: row for row in timers}
            assert by_key[f"task_reminder:{task}:+0"].due_at == at_tehran(due, 9)
            escalate = WorkCalendar().add_working_days(due, 3)
            assert by_key[f"task_escalation:{task}"].due_at == at_tehran(escalate, 10)
            assert by_key[f"task_reminder:{task}:+1"].status == "fired"
            [retry] = [row for row in timers if row.attempts == 2]
            assert retry.due_at == at_tehran(start, 13)


async def test_second_move_replans_checkin_windows_and_payloads(
    app: FastAPI, client: AsyncClient
) -> None:
    hire, start, _ = await schedule(app)
    await move_day(client, hire, start + timedelta(days=7))
    later = start + timedelta(days=14)
    await move_day(client, hire, later)
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        timers = (
            await session.scalars(select(JourneyTimer).where(JourneyTimer.new_hire_id == hire))
        ).all()
        current = {row.key: row for row in timers if row.status == "scheduled"}
        calendar = WorkCalendar()
        for days in (30, 60, 90):
            key = f"{hire}:d{days}"
            first = calendar.next_working_day(later + timedelta(days=days))
            opened = current[f"checkin_open:{key}"]
            assert opened.due_at == at_tehran(first, 9)
            assert opened.payload["opens_on"] == first.isoformat()
            reminder = current[f"checkin_reminder:{key}"]
            assert reminder.due_at == at_tehran(calendar.add_working_days(first, 3), 9)
            closed = current[f"checkin_close:{key}"]
            assert closed.due_at == at_tehran(first + timedelta(days=14), 18)
        [retry] = [row for row in timers if row.attempts == 2]
        assert retry.due_at == at_tehran(start, 13)


async def test_existing_non_default_deadline_kept_on_both_sides_of_migration(
    app: FastAPI, client: AsyncClient, local_urls: tuple[str, str]
) -> None:
    hire, start, task = await schedule(app)
    first = start + timedelta(days=7)
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        old = await session.get_one(Task, task)
        old.due_date = first
    await anyio.to_thread.run_sync(command.downgrade, config(local_urls[0]), "0010")
    await anyio.to_thread.run_sync(command.upgrade, config(local_urls[0]), "head")
    await move_day(client, hire, first)
    review = await move_day(client, hire, first + timedelta(days=7))
    assert [row.due_date for row in review.fixed_tasks if row.id == task] == [first]


async def test_draft_date_edits_keep_overrides_but_move_relative_tasks(
    app: FastAPI, client: AsyncClient
) -> None:
    hire, start, task = await schedule(app)
    first = start + timedelta(days=7)
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        record = await session.get_one(NewHire, hire)
        record.status = "draft"
        record.source = "manual"
        record.source_ref = None
        record.contract_signed_at = None
        [contract] = (
            await session.scalars(select(Contract).where(Contract.new_hire_id == hire))
        ).all()
        await session.delete(contract)
        manual = await session.scalar(
            select(Task).where(Task.new_hire_id == hire, Task.template_task_id == "manual")
        )
        manual.due_date = start
    edit = await client.patch(f"/v1/tasks/{task}", json={"due_date": first.isoformat()})
    assert edit.status_code == 200, edit.text
    for day in (first, first + timedelta(days=7)):
        path = f"/v1/new-hires/{hire}"
        current = await client.get(path)
        response = await client.patch(
            path,
            json={"start_date": day.isoformat()},
            headers={"If-Match": current.headers["etag"]},
        )
        assert response.status_code == 200, response.text
        async with app.state.sessionmaker() as session, session.begin():
            await set_tenant(session, ORG)
            items = (await session.scalars(select(Task).where(Task.new_hire_id == hire))).all()
            by_id = {item.template_task_id: item.due_date for item in items}
            assert by_id["prepare"] == first
            assert by_id["manual"] == day
