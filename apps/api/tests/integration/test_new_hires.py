"""New hires: register, duplicates, visibility, ETag, withdrawal and restore, CSV import, drafts
recorded in Core by other products, bulk actions, timeline and readiness."""

import secrets
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from pazira_api.domain.calendar import tehran_today
from pazira_api.events.consumer import handle
from pazira_api.events.handlers import HANDLERS
from pazira_common.cloudevents import dumps, loads, make_event

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def typed(mobile: str) -> str:
    """``+989121234567`` as HR types it: ``0912 123 4567``."""
    local = "0" + mobile.removeprefix("+98")
    return f"{local[:4]} {local[4:7]} {local[7:]}"


def next_friday() -> str:
    day = tehran_today() + timedelta(days=10)
    while day.weekday() != 4:
        day += timedelta(days=1)
    return day.isoformat()


async def test_register_warns_and_rejects_duplicates(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire(start_date=next_friday())
    assert [w["code"] for w in hire["warnings"]] == ["start_date_not_working_day"]
    assert "جمعه" in hire["warnings"][0]["detail"]
    duplicate = await scenario.client.post(
        "/v1/new-hires",
        json={
            "name_fa": "نیلوفر دوم",
            "mobile": typed(scenario.mobile),  # the same mobile, written another way
            "position_title": "کارشناس",
            "start_date": scenario.start_date(),
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["possible_duplicate_of"] == hire["id"]
    bad = await scenario.client.post(
        "/v1/new-hires",
        json={
            "name_fa": "علی",
            "mobile": "12345",
            "position_title": "x",
            "start_date": "2026-11-01",
        },
    )
    assert bad.status_code == 422
    unknown_manager = await scenario.client.post(
        "/v1/new-hires",
        json={
            "name_fa": "علی",
            "mobile": "09121112233",
            "position_title": "x",
            "start_date": scenario.start_date(),
            "manager_user_id": "usr_nobody",
        },
    )
    assert unknown_manager.status_code == 422
    assert unknown_manager.json()["field"] == "manager_user_id"


async def test_idempotency_key_replays_the_same_response(scenario: Any) -> None:
    await scenario.setup_org()
    scenario.hr()
    body = {
        "name_fa": "سارا",
        "mobile": "09125556677",
        "position_title": "کارشناس",
        "start_date": scenario.start_date(),
    }
    headers = {"Idempotency-Key": "4e3c1d7a-0000-4000-8000-000000000001"}
    first = await scenario.client.post("/v1/new-hires", json=body, headers=headers)
    second = await scenario.client.post("/v1/new-hires", json=body, headers=headers)
    assert first.status_code == second.status_code == 201
    assert second.json() == first.json()
    assert second.headers["idempotent-replayed"] == "true"
    reused = await scenario.client.post(
        "/v1/new-hires", json={**body, "name_fa": "دیگری"}, headers=headers
    )
    assert reused.status_code == 422
    assert reused.json()["code"] == "idempotency_key_reused"


async def test_visibility_by_role_and_organisation(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    client: AsyncClient = scenario.client
    as_user("usr_manager")
    team = (await client.get("/v1/new-hires")).json()["items"]
    assert [h["id"] for h in team] == [hire["id"]]
    assert (await client.get(f"/v1/new-hires/{hire['id']}/timeline")).status_code == 200
    as_user("usr_buddy")
    limited = (await client.get(f"/v1/new-hires/{hire['id']}")).json()
    assert set(limited) == {"id", "name_fa", "position_title", "department", "start_date", "status"}
    assert (await client.get("/v1/new-hires")).json()["items"] == []
    as_user("usr_member")
    assert (await client.get(f"/v1/new-hires/{hire['id']}")).status_code == 404
    denied = await client.post(
        "/v1/new-hires",
        json={
            "name_fa": "x y",
            "mobile": "09121110000",
            "position_title": "x",
            "start_date": scenario.start_date(),
        },
    )
    assert denied.status_code == 403
    as_user("usr_other", org="org_other")
    assert (await client.get(f"/v1/new-hires/{hire['id']}")).status_code == 404
    as_user("usr_hr", scopes=frozenset({"pazira.new_hires:read"}))
    no_scope = await client.patch(f"/v1/new-hires/{hire['id']}", json={})
    assert no_scope.status_code == 403
    assert no_scope.json()["required_scope"] == "pazira.new_hires:write"


async def test_patch_needs_if_match_and_recomputes_tasks(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    client: AsyncClient = scenario.client
    url = f"/v1/new-hires/{hire['id']}"
    member = scenario.uid("usr_member")
    missing = await client.patch(url, json={"buddy_user_id": member})
    assert missing.status_code == 428
    stale = await client.patch(url, json={"buddy_user_id": member}, headers={"If-Match": '"999"'})
    assert stale.status_code == 412
    etag = (await client.get(url)).headers["etag"]
    later = (date.fromisoformat(hire["start_date"]) + timedelta(days=14)).isoformat()
    moved = await client.patch(
        url, json={"start_date": later, "buddy_user_id": member}, headers={"If-Match": etag}
    )
    assert moved.status_code == 200, moved.text
    assert moved.headers["etag"] != etag
    tasks = (await client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()["items"]
    lunch = next(t for t in tasks if t["template_task_id"] == "first_lunch")
    assert lunch["assignee_user_id"] == member
    assert lunch["due_date"] >= later
    closed_field = await client.patch(
        url, json={"employment_kind": "permanent"}, headers={"If-Match": moved.headers["etag"]}
    )
    assert closed_field.status_code == 200  # still a draft: kind may change


async def test_withdraw_cancels_work_and_restore_brings_it_back(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    client: AsyncClient = scenario.client
    await scenario.ok("POST", f"/v1/new-hires/{hire['id']}/invite", json={})
    withdrawn = await scenario.ok(
        "POST", f"/v1/new-hires/{hire['id']}/withdraw", json={"reason": "candidate_withdrew"}
    )
    assert withdrawn["status"] == "withdrawn"
    events = await scenario.events("pazira.new_hire.withdrawn")
    assert events[0]["data"]["stage"] == "before_offer"
    assert events[0]["data"]["reason"] == "candidate_withdrew"
    tasks = (await client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()["items"]
    assert tasks == []  # cancelled tasks are not listed
    restored = await scenario.ok("POST", f"/v1/new-hires/{hire['id']}/restore")
    assert restored["status"] == "invited"
    tasks = (await client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()["items"]
    assert tasks
    again = await client.post(f"/v1/new-hires/{hire['id']}/restore")
    assert again.status_code == 409


async def test_delete_only_never_invited_drafts(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    other = await scenario.create_hire(mobile="09127778899", name_fa="کاوه مرادی")
    await scenario.ok("POST", f"/v1/new-hires/{other['id']}/invite", json={})
    response = await scenario.client.delete(f"/v1/new-hires/{other['id']}")
    assert response.status_code == 409
    response = await scenario.client.delete(f"/v1/new-hires/{hire['id']}")
    assert response.status_code == 204
    assert (await scenario.client.get(f"/v1/new-hires/{hire['id']}")).status_code == 404


async def test_csv_import_dry_run_then_create(scenario: Any) -> None:
    await scenario.setup_org()
    scenario.hr()
    start = scenario.start_date()
    csv = (
        "نام,موبایل,عنوان شغل,تاریخ شروع,مدیر,محل کار\n"
        f"مریم حسینی,09135554433,کارشناس فروش,{start},{scenario.uid('usr_manager')},دفتر مرکزی\n"
        f"بدون موبایل,,حسابدار,{start},,\n"
    )
    files = {"file": ("hires.csv", csv.encode(), "text/csv")}
    dry = await scenario.ok(
        "POST", "/v1/new-hires/import", 201, files=files, data={"dry_run": "true"}
    )
    assert (dry["rows_total"], dry["rows_ok"], dry["rows_failed"]) == (2, 1, 1)
    assert dry["report"][1]["errors"] == ["invalid_mobile"]
    assert dry["created_new_hire_ids"] == []
    real = await scenario.ok(
        "POST", "/v1/new-hires/import", 201, files=files, data={"dry_run": "false"}
    )
    assert len(real["created_new_hire_ids"]) == 1
    again = await scenario.ok("GET", f"/v1/new-hires/import/{real['id']}")
    assert again["rows_ok"] == 1
    duplicate = await scenario.ok(
        "POST", "/v1/new-hires/import", 201, files=files, data={"dry_run": "true"}
    )
    assert "duplicate_open_new_hire" in duplicate["report"][0]["errors"]


async def test_csv_import_takes_any_newline_and_refuses_broken_files(scenario: Any) -> None:
    await scenario.setup_org()
    scenario.hr()
    start = scenario.start_date()
    mac = f"name,mobile,title,start_date\rمریم حسینی,09135554433,کارشناس فروش,{start}\r"
    report = await scenario.ok(
        "POST", "/v1/new-hires/import", 201, files={"file": ("mac.csv", mac.encode(), "text/csv")}
    )
    assert (report["rows_ok"], report["rows_failed"]) == (1, 0)
    for content in ("name\nمریم\x00\n", 'name\n"' + "x" * 200_000 + '"\n'):
        broken = await scenario.client.post(
            "/v1/new-hires/import", files={"file": ("bad.csv", content.encode(), "text/csv")}
        )
        assert broken.status_code == 422, broken.text
        assert broken.json()["code"] == "validation_error"


async def test_null_for_a_field_that_needs_a_value_is_422(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    client: AsyncClient = scenario.client
    url = f"/v1/new-hires/{hire['id']}"
    etag = (await client.get(url)).headers["etag"]
    unset = await client.patch(url, json={"start_date": None}, headers={"If-Match": etag})
    assert (unset.status_code, unset.json()["fields"]) == (422, ["start_date"])
    cleared = await client.patch(url, json={"buddy_user_id": None}, headers={"If-Match": etag})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["buddy_user_id"] is None


async def test_dates_outside_1900_to_2100_are_refused(scenario: Any) -> None:
    await scenario.setup_org()
    scenario.hr()
    ancient = await scenario.client.post(
        "/v1/new-hires",
        json={
            "name_fa": "کاوه مرادی",
            "mobile": "09127778899",
            "position_title": "انباردار",
            "start_date": "0001-01-01",
        },
    )
    assert ancient.status_code == 422
    assert ancient.json()["errors"][0]["type"] == "date_out_of_range"
    far = "name,mobile,title,start_date\nکاوه مرادی,09127778899,انباردار,9999-01-01\n"
    report = await scenario.ok(
        "POST", "/v1/new-hires/import", 201, files={"file": ("far.csv", far.encode(), "text/csv")}
    )
    assert report["report"][0]["errors"] == ["invalid_start_date"]


async def test_hires_recorded_in_core_become_drafts_for_hr(scenario: Any, people: Any) -> None:
    """Fori records an accepted applicant's hire in Core, with their agreement for Pazira to read
    it; Core's ``core.hire.recorded`` makes a draft HR confirms before anything starts. The offer
    was accepted in Fori, so Pazira starts from the contract."""
    await scenario.setup_org()
    org = scenario.org()
    runtime = scenario.app.state.runtime
    owner = people.person("usr_admin")
    applicant = {
        "name": "مریم حسینی",
        "mobile": people.random_mobile(),
        "position_title": "کارشناس فروش",
        "start_date": scenario.start_date(),
        "department": "شعبه‌ی ونک",
        "employment_type": "part_time",
    }

    async def recorded(ref: str, nth: int = 1) -> bytes:
        raw: bytes = await scenario.core_event(
            "core.hire.recorded", lambda d: d["ref_id"] == ref and d["org_id"] == org, nth
        )
        return raw

    ref = "app_" + secrets.token_hex(6)
    people.core.fori_records_hire(org, owner, ref, applicant, consented=True)
    first = await recorded(ref)
    # the event names the record only; the person's details stay sealed in Core
    assert loads(first)["data"] == {
        "product": "fori",
        "ref_id": ref,
        "org_id": org,
        "user_id": None,
    }
    assert await handle(runtime, HANDLERS, first)
    assert not await handle(runtime, HANDLERS, first)  # redelivered: already processed
    # Fori records the same hire again (a corrected start date): the same draft
    people.core.fori_records_hire(org, owner, ref, applicant, consented=True)
    assert await handle(runtime, HANDLERS, await recorded(ref, nth=2))
    # the applicant did not agree to Pazira reading it: nothing to start from
    private = "app_" + secrets.token_hex(6)
    people.core.fori_records_hire(org, owner, private, applicant, consented=False)
    assert await handle(runtime, HANDLERS, await recorded(private))

    # nobody is lost without a word: HR hears that one more person has to be added by hand
    assert scenario.notified("usr_hr", "hire_without_details")
    assert not scenario.notified("usr_member", "hire_without_details")

    scenario.hr()
    drafts = await scenario.ok("GET", "/v1/drafts")
    assert drafts["count"] == 1
    draft = drafts["items"][0]
    assert draft["source"] == "fori"
    assert draft["source_ref"] == {"product": "fori", "ref_id": ref}
    assert draft["name_fa"] == "مریم حسینی"
    assert draft["position_title"] == "کارشناس فروش"
    detail = await scenario.ok("GET", f"/v1/new-hires/{draft['id']}")
    assert detail["department"] == "شعبه‌ی ونک"
    assert detail["employment_kind"] == "part_time"
    tasks = (await scenario.client.get("/v1/tasks", params={"new_hire_id": draft["id"]})).json()
    assert tasks["items"] == []
    invite = await scenario.client.post(f"/v1/new-hires/{draft['id']}/invite", json={})
    assert invite.status_code == 409
    confirmed = await scenario.ok("POST", f"/v1/new-hires/{draft['id']}/confirm", json={})
    assert not confirmed["needs_review"]
    tasks = (await scenario.client.get("/v1/tasks", params={"new_hire_id": draft["id"]})).json()
    assert tasks["items"]
    offer = await scenario.client.post(f"/v1/new-hires/{draft['id']}/offers", json={})
    assert offer.status_code == 409  # accepted in Fori: the contract comes next
    # everyone with Pazira's people-ops role hears of it in Resana's bell
    assert scenario.notified("usr_hr", "draft_from_source")
    assert not scenario.notified("usr_member", "draft_from_source")


async def test_the_previous_cores_fori_event_makes_the_same_draft(
    scenario: Any, people: Any
) -> None:
    """``PAZIRA_LEGACY_HIRE_EVENTS``: a deployment on the previous Core still gets
    ``fori.candidate.hired`` with the organisation in the CloudEvents ``tenantid`` extension. The
    hire itself is read from Core as for ``core.hire.recorded``, so Fori's record (here in Core
    v2) is what the draft starts from."""
    from pazira_api.events import legacy

    await scenario.setup_org()
    org = scenario.org()
    runtime = scenario.app.state.runtime
    ref = "app_" + secrets.token_hex(6)
    people.core.fori_records_hire(
        org,
        people.person("usr_admin"),
        ref,
        {
            "name": "رضا قاسمی",
            "mobile": people.random_mobile(),
            "position_title": "انباردار",
            "start_date": scenario.start_date(),
        },
        consented=True,
    )
    event = make_event(
        type="fori.candidate.hired",
        source="//fori.resana.ai/fori-api",
        subject=ref,
        tenant_id=org,
        data={"application_id": ref, "applicant_id": "apc_f1", "source": "walk_in"},
    )
    assert await handle(runtime, legacy.HANDLERS, dumps(event))
    scenario.hr()
    drafts = (await scenario.ok("GET", "/v1/drafts"))["items"]
    assert [(d["source"], d["source_ref"]) for d in drafts] == [
        ("fori", {"product": "fori", "ref_id": ref})
    ]
    # the new consumer does not know the previous Core's events
    assert not await handle(runtime, HANDLERS, dumps(event))


async def test_bulk_actions_report_each_result(scenario: Any) -> None:
    await scenario.setup_org()
    first = await scenario.create_hire()
    second = await scenario.create_hire(mobile="09127778899", name_fa="کاوه مرادی")
    later = scenario.start_date(20)
    result = await scenario.ok(
        "POST",
        "/v1/new-hires/bulk",
        json={
            "new_hire_ids": [first["id"], second["id"], "nh_missing"],
            "action": "change_start_date",
            "start_date": later,
        },
    )
    assert [r["ok"] for r in result["results"]] == [True, True, False]
    assert result["results"][2]["error"] == "not-found"
    empty = await scenario.client.post(
        "/v1/new-hires/bulk", json={"new_hire_ids": [""], "action": "invite"}
    )
    assert empty.status_code == 422  # a result never echoes an id the API could not have issued
    invited = await scenario.ok(
        "POST", "/v1/new-hires/bulk", json={"new_hire_ids": [first["id"]], "action": "invite"}
    )
    assert invited["results"][0]["ok"]
    missing = await scenario.client.post(
        "/v1/new-hires/bulk", json={"new_hire_ids": [first["id"]], "action": "apply_template"}
    )
    assert missing.status_code == 422


async def test_timeline_readiness_team_and_template_swap(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    client: AsyncClient = scenario.client
    await scenario.ok("POST", f"/v1/new-hires/{hire['id']}/invite", json={})
    timeline = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}/timeline")
    assert [i["kind"] for i in timeline["items"]] == ["created", "invited"]
    readiness = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}/readiness")
    assert readiness["readiness"] == "blocked"
    assert {g["code"] for g in readiness["gaps"]} >= {"contract_not_signed", "documents_missing"}
    assert readiness["documents"]["missing"] == 4
    team = await scenario.ok(
        "PUT",
        f"/v1/new-hires/{hire['id']}/team",
        json={
            "items": [{"user_id": scenario.uid("usr_it"), "role": "IT", "intro": "مسئول دسترسی‌ها"}]
        },
    )
    assert team["items"][0]["user_id"] == scenario.uid("usr_it")
    template = await scenario.ok(
        "POST",
        "/v1/onboarding-templates",
        201,
        json={
            "name": "فروش",
            "tasks": [
                {"id": "crm", "title_fa": "دسترسی CRM", "owner_role": "it", "offset_days": -1}
            ],
        },
    )
    preview = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/apply-template",
        json={"onboarding_template_id": template["id"], "dry_run": True},
    )
    assert [a["template_task_id"] for a in preview["add"]] == ["crm"]
    assert {c["title_fa"] for c in preview["cancel"]} >= {"آماده‌سازی لپ‌تاپ"}
    await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/apply-template",
        json={"onboarding_template_id": template["id"], "dry_run": False},
    )
    tasks = (await client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()["items"]
    assert {t["template_task_id"] for t in tasks} == {
        "crm",
        "fixed:insurance_list",
        "fixed:personnel_file",
    }
    filtered = (await client.get("/v1/new-hires", params={"q": "نيلوفر"})).json()["items"]
    assert [h["id"] for h in filtered] == [hire["id"]]  # Arabic yeh finds Persian yeh
