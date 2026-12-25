"""Onboarding: templates, tasks with gates and dependencies, HR's fixed tasks, bulk and ad-hoc
tasks, the private ICS feed, equipment with receipt, and the first-week agenda."""

import time
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient

from pazira_common.persian import to_persian_digits

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_onboarding_templates_crud(scenario: Any) -> None:
    await scenario.setup_org()
    scenario.hr()
    client: AsyncClient = scenario.client
    listed = await scenario.ok("GET", "/v1/onboarding-templates")
    default = listed["items"][0]
    assert default["is_default"]
    assert {t["id"] for t in default["tasks"]} >= {"laptop", "accounts", "goals_30"}
    cycle = await client.post(
        "/v1/onboarding-templates",
        json={
            "name": "حلقه",
            "tasks": [
                {"id": "a", "title_fa": "الف", "depends_on": ["b"]},
                {"id": "b", "title_fa": "ب", "depends_on": ["a"]},
            ],
        },
    )
    assert cycle.status_code == 422
    created = await scenario.ok(
        "POST",
        "/v1/onboarding-templates",
        201,
        json={
            "name": "انبار",
            "applies_to": {"departments": ["انبار"]},
            "tasks": [
                {
                    "id": "safety",
                    "title_fa": "آموزش ایمنی",
                    "owner_role": "manager",
                    "offset_days": 1,
                }
            ],
        },
    )
    url = f"/v1/onboarding-templates/{created['id']}"
    etag = (await client.get(url)).headers["etag"]
    renamed = await scenario.ok(
        "PATCH", url, json={"name": "انبار و پخش"}, headers={"If-Match": etag}
    )
    assert renamed["name"] == "انبار و پخش"
    copy = await scenario.ok("POST", f"{url}/duplicate", 201, json={})
    assert copy["name"].endswith("(رونوشت)")
    hire = await scenario.create_hire(department="انبار", mobile="09127778899")
    assert hire["onboarding_template_id"] == created["id"]  # chosen by the rules
    in_use = await client.delete(url)
    assert in_use.status_code == 409
    assert (await client.delete(f"/v1/onboarding-templates/{copy['id']}")).status_code == 204


async def test_tasks_gates_dependencies_and_fixed_tasks(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    client: AsyncClient = scenario.client
    tasks = (await client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()["items"]
    by_id = {t["template_task_id"]: t for t in tasks}
    as_user("usr_manager")
    blocked = await client.patch(f"/v1/tasks/{by_id['goals_30']['id']}", json={"status": "done"})
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "dependency_not_done"
    assert blocked.json()["depends_on"] == ["first_week_plan"]
    fixed = await client.patch(
        f"/v1/tasks/{by_id['fixed:insurance_list']['id']}", json={"status": "done"}
    )
    assert fixed.status_code == 403
    await scenario.ok(
        "PATCH", f"/v1/tasks/{by_id['first_week_plan']['id']}", json={"status": "done"}
    )
    await scenario.ok("PATCH", f"/v1/tasks/{by_id['goals_30']['id']}", json={"status": "done"})
    as_user("usr_it")
    mine = await scenario.ok("GET", "/v1/tasks", params={"mine": "true"})
    assert {t["template_task_id"] for t in mine["items"]} == {"laptop", "accounts"}
    accounts = by_id["accounts"]
    ticked = await scenario.ok(
        "PATCH",
        f"/v1/tasks/{accounts['id']}",
        json={"access_items": [{"name": "VPN", "done": True}]},
    )
    assert [i["done"] for i in ticked["access_items"]] == [False, True, False]
    reassign = await client.patch(
        f"/v1/tasks/{accounts['id']}", json={"assignee_user_id": scenario.uid("usr_member")}
    )
    assert reassign.status_code == 403
    result = await scenario.ok(
        "POST",
        "/v1/tasks/bulk",
        json={
            "task_ids": [by_id["laptop"]["id"], accounts["id"], by_id["first_lunch"]["id"]],
            "action": "done",
        },
    )
    assert [r["ok"] for r in result["results"]] == [True, True, False]
    scenario.hr()
    no_reason = await client.patch(
        f"/v1/tasks/{by_id['fixed:personnel_file']['id']}", json={"status": "skipped"}
    )
    assert no_reason.status_code == 422
    await scenario.ok(
        "PATCH",
        f"/v1/tasks/{by_id['fixed:personnel_file']['id']}",
        json={"status": "skipped", "skip_reason": "پرونده در سامانه‌ی قبلی هست"},
    )
    await scenario.ok(
        "PATCH", f"/v1/tasks/{by_id['fixed:insurance_list']['id']}", json={"status": "done"}
    )
    as_user("usr_buddy")
    await scenario.ok(
        "PATCH", f"/v1/tasks/{by_id['first_lunch']['id']}", json={"status": "skipped"}
    )  # optional: the buddy may skip it
    scenario.new_hire()
    portal_tasks = await scenario.ok("GET", "/v1/portal/tasks")
    profile_task = next(
        t for t in portal_tasks["items"] if t["template_task_id"] == "portal_profile"
    )
    assert profile_task["status"] == "pending"  # documents are still missing
    await scenario.ok("PATCH", f"/v1/portal/tasks/{profile_task['id']}", json={"status": "done"})
    completed = await scenario.events("pazira.onboarding.completed")
    assert len(completed) == 1
    assert completed[0]["data"]["required_tasks"] == 7
    scenario.hr()
    detail = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}")
    assert detail["onboarding_completed_at"] is not None
    assigned = await scenario.events("pazira.task.assigned")
    assert {e["data"]["owner_role"] for e in assigned} >= {"it", "manager", "hr", "new_hire"}


async def test_ad_hoc_tasks_and_the_ics_feed(scenario: Any, as_user: Callable[..., Any]) -> None:
    hire, _ = await scenario.signed_hire()
    as_user("usr_manager")
    task = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/tasks",
        201,
        json={
            "title_fa": "معرفی به مشتری کلیدی",
            "owner_role": "buddy",
            "due_date": scenario.start_date(15),
        },
    )
    assert task["assignee_user_id"] == scenario.uid("usr_buddy")
    assert task["active"]
    as_user("usr_buddy")
    feed = await scenario.ok("POST", "/v1/tasks/feed")
    token = feed["url"].split("token=")[1]
    calendar = await scenario.client.get("/v1/tasks/feed.ics", params={"token": token})
    assert calendar.status_code == 200
    assert calendar.headers["content-type"].startswith("text/calendar")
    assert "BEGIN:VCALENDAR" in calendar.text
    assert task["id"] in calendar.text
    replaced = await scenario.ok("POST", "/v1/tasks/feed")
    old = await scenario.client.get("/v1/tasks/feed.ics", params={"token": token})
    assert old.status_code == 404
    assert replaced["url"] != feed["url"]
    await scenario.client.delete("/v1/tasks/feed")
    revoked = await scenario.client.get(
        "/v1/tasks/feed.ics", params={"token": replaced["url"].split("token=")[1]}
    )
    assert revoked.status_code == 404


async def test_equipment_handover_and_high_value_receipt(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    as_user("usr_it")
    laptop = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/equipment",
        201,
        json={"kind": "laptop", "description": "لپ‌تاپ Lenovo T14", "serial_no": "PF-1234"},
    )
    assert laptop["high_value"]
    card = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/equipment",
        201,
        json={"kind": "access_card", "description": "کارت تردد"},
    )
    spare = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/equipment",
        201,
        json={"kind": "other", "description": "ماوس"},
    )
    assert (await scenario.client.delete(f"/v1/equipment/{spare['id']}")).status_code == 204
    for item in (laptop, card):
        handed = await scenario.ok(
            "PATCH", f"/v1/equipment/{item['id']}", json={"status": "handed_over"}
        )
        assert handed["status"] == "handed_over"
    as_user("usr_member")
    assert (await scenario.client.get(f"/v1/new-hires/{hire['id']}/equipment")).status_code == 404
    scenario.new_hire()
    items = await scenario.ok("GET", "/v1/portal/equipment")
    assert len(items["items"]) == 2
    simple = await scenario.ok("POST", f"/v1/portal/equipment/{card['id']}/acknowledge", json={})
    assert simple["status"] == "acknowledged"
    asked = time.time()
    step = await scenario.ok("POST", f"/v1/portal/equipment/{laptop['id']}/acknowledge", json={})
    assert step["status"] == "code_required"  # a high-value item: the code Core texts them
    code = scenario.sms_code(scenario.mobile, after=asked)
    done = await scenario.ok(
        "POST",
        f"/v1/portal/equipment/{laptop['id']}/acknowledge",
        json={"challenge_id": step["challenge_id"], "code": to_persian_digits(code)},
    )
    assert done["status"] == "acknowledged"
    letters = await scenario.ok("GET", "/v1/portal/letters")
    receipt = next(x for x in letters["items"] if x["kind"] == "equipment_receipt")
    assert "PF-1234" in receipt["body_html"]
    as_user("usr_it")
    late = await scenario.client.patch(f"/v1/equipment/{laptop['id']}", json={"serial_no": "x"})
    assert late.status_code == 409


async def test_first_week_agenda_published_to_the_portal(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    as_user("usr_manager")
    preset = await scenario.ok(
        "POST", f"/v1/new-hires/{hire['id']}/agenda", 201, json={"preset": "first_day"}
    )
    assert [i["title"] for i in preset["items"]] == [
        "ورود و خوش‌آمد",
        "آشنایی با تیم",
        "ناهار با همراه",
    ]
    assert preset["items"][2]["with_user_ids"] == [scenario.uid("usr_buddy")]
    extra = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/agenda",
        201,
        json={
            "title": "جلسه با مدیر مالی",
            "starts_at": f"{hire['start_date']}T11:00:00+03:30",
            "with_user_ids": [scenario.uid("usr_manager"), "usr_nobody"],
            "meeting_url": "https://meet.example/x",
        },
    )
    assert extra["items"][0]["with_user_ids"] == [scenario.uid("usr_manager")]
    missing = await scenario.client.post(f"/v1/new-hires/{hire['id']}/agenda", json={})
    assert missing.status_code == 422
    scenario.new_hire()
    before = await scenario.ok("GET", "/v1/portal/first-week")
    assert before["items"] == []
    as_user("usr_manager")
    published = await scenario.ok("POST", f"/v1/new-hires/{hire['id']}/agenda/publish")
    assert all(i["published_at"] for i in published["items"])
    # everyone in the plan is invited; the new hire sees it in the portal
    assert scenario.notified("usr_manager", "agenda_published")
    assert scenario.notified("usr_buddy", "agenda_published")
    assert scenario.notified("usr_niloofar", "first_week_published")
    ics = await scenario.client.get(f"/v1/new-hires/{hire['id']}/agenda.ics")
    assert ics.text.count("BEGIN:VEVENT") == 4
    item_id = extra["items"][0]["id"]
    moved = await scenario.ok("PATCH", f"/v1/agenda-items/{item_id}", json={"place": "اتاق جلسه ۲"})
    assert moved["place"] == "اتاق جلسه ۲"
    assert scenario.notified("usr_manager", "agenda_updated")
    scenario.new_hire()
    after = await scenario.ok("GET", "/v1/portal/first-week")
    assert len(after["items"]) == 4
    assert after["address"] == "تهران، آزادی ۱۰"
    team = await scenario.ok("GET", "/v1/portal/team")
    assert team["manager"]["name"] == "بهرام کریمی"
    assert team["buddy"]["user_id"] == scenario.uid("usr_buddy")
    scenario.hr()
    tasks = (await scenario.client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()
    plan = next(t for t in tasks["items"] if t["template_task_id"] == "first_week_plan")
    assert plan["status"] == "done"  # publishing the plan closes the manager's task
    assert (await scenario.client.delete(f"/v1/agenda-items/{item_id}")).status_code == 204


async def test_null_clears_optional_fields_and_is_refused_for_required_ones(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    task = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/tasks",
        201,
        json={"title_fa": "پیگیری", "due_date": scenario.start_date(15), "notes": "یادداشت"},
    )
    cleared = await scenario.ok(
        "PATCH",
        f"/v1/tasks/{task['id']}",
        json={"access_items": None, "status": None, "due_date": None, "notes": None},
    )
    assert (cleared["status"], cleared["due_date"], cleared["notes"]) == ("pending", None, None)
    far = await scenario.client.patch(f"/v1/tasks/{task['id']}", json={"due_date": "0001-01-02"})
    assert far.status_code == 422
    assert far.json()["errors"][0]["type"] == "date_out_of_range"
    template = (await scenario.ok("GET", "/v1/onboarding-templates"))["items"][0]
    url = f"/v1/onboarding-templates/{template['id']}"
    etag = (await scenario.client.get(url)).headers["etag"]
    emptied = await scenario.client.patch(url, json={"tasks": None}, headers={"If-Match": etag})
    assert (emptied.status_code, emptied.json()["fields"]) == (422, ["tasks"])

    as_user("usr_it")
    phone = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/equipment",
        201,
        json={"kind": "phone", "description": "گوشی همراه"},
    )
    unnamed = await scenario.client.patch(
        f"/v1/equipment/{phone['id']}", json={"description": None}
    )
    assert (unnamed.status_code, unnamed.json()["fields"]) == (422, ["description"])

    as_user("usr_manager")
    agenda = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/agenda",
        201,
        json={
            "title": "جلسه با مدیر",
            "starts_at": f"{hire['start_date']}T11:00:00+03:30",
            "with_user_ids": [scenario.uid("usr_manager")],
        },
    )
    item = f"/v1/agenda-items/{agenda['items'][0]['id']}"
    unscheduled = await scenario.client.patch(item, json={"starts_at": None, "title": None})
    assert (unscheduled.status_code, unscheduled.json()["fields"]) == (422, ["starts_at", "title"])
    alone = await scenario.ok("PATCH", item, json={"with_user_ids": None, "place": None})
    assert (alone["with_user_ids"], alone["place"]) == ([], None)


async def test_follow_through_preserves_a_newer_plan(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    as_user("usr_manager")
    task = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/tasks",
        201,
        json={"title_fa": "مرور دسترسی", "owner_role": "buddy"},
    )
    path = f"/v1/tasks/{task['id']}"
    client = scenario.client
    first = await client.get(path)
    version = {"If-Match": first.headers["etag"]}
    as_user("usr_buddy")
    denied = await client.patch(path, headers=version, json={"due_date": scenario.start_date(3)})
    assert denied.status_code == 403
    saved = await client.patch(path, headers=version, json={"notes": "Waiting for IT"})
    assert saved.status_code == 200
    as_user("usr_manager")
    stale = await client.patch(path, headers=version, json={"notes": "Replace", "status": "done"})
    assert stale.status_code == 412
    current = await scenario.ok("GET", path)
    assert current["status"] == "pending"
    assert current["notes"] == "Waiting for IT"
    closed = await client.patch(
        path, headers={"If-Match": saved.headers["etag"]}, json={"status": "done"}
    )
    assert closed.json()["completed_at"]
    reopened = await scenario.ok("PATCH", path, json={"status": "pending"})
    assert reopened["completed_at"] is None
    assert reopened["notes"] == "Waiting for IT"
