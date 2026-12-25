"""Privacy by code (DSR export and erasure with legal hold, consent withdrawal, retention), the
personnel file and exports, the scheduled jobs, settings and webhooks, and the ops endpoints.

Core's events are the ones Core really published on its bus (``scenario.core_event``), handed to
Pazira's consumer as it receives them."""

import base64
import io
import json
import re
import zipfile
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select, update

from pazira_api.db import system_session, tenant_session
from pazira_api.events.consumer import handle
from pazira_api.events.handlers import HANDLERS
from pazira_api.jobs import JobContext
from pazira_api.models import Contract, Document, DsrRecord, NewHire, PersonalInfo
from pazira_api.platform.http import HttpPlatform
from pazira_api.services import journeys, privacy

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

NATIONAL_ID = "0084575948"  # the new hire's, as conftest's profile step enters it


def jobs_ctx(scenario: Any) -> JobContext:
    state = scenario.app.state
    return JobContext(state.settings, state.sessionmaker, state.platform)


async def test_an_access_request_exports_the_onboarding(
    scenario: Any, platform: HttpPlatform
) -> None:
    """The person asks Resana for their data: Pazira answers Core's request with an archive of
    every onboarding of theirs, contracts included."""
    await scenario.signed_hire()
    person = scenario.people.person("usr_niloofar")
    dsr_id = scenario.core.request_dsr(person, "access")
    asked = await scenario.core_event("core.dsr.requested", lambda d: d["dsr_id"] == dsr_id)
    assert await handle(scenario.app.state.runtime, HANDLERS, asked)
    async with system_session(scenario.app.state.sessionmaker) as session:
        record = await session.get(DsrRecord, dsr_id)
        assert record is not None
        assert (record.kind, record.status) == ("export", "completed")
        assert record.export_file_key is not None
        file_id = record.export_file_key.removeprefix("core:")
    sent = json.loads(await platform.download_file(file_id))
    [kept] = sent["organisations"][scenario.org()]
    assert {"onboarding.json", "personal_info.json", "bank_account.json"} <= set(kept)
    assert kept["onboarding.json"]["name_fa"]
    contract = next(value for name, value in kept.items() if name.startswith("contracts/"))
    assert base64.b64decode(contract["content"]).startswith(b"%PDF")
    mine = next(d for d in scenario.core.my_dsr(person) if d["id"] == dsr_id)
    assert "pazira" in mine["products"]


async def test_a_deleted_account_is_erased_after_hr_had_a_week(scenario: Any) -> None:
    """The new hire deletes their Resana account. Core erases it and tells every product: Pazira
    keeps the signed contract (legal hold), gives HR seven days to export the personnel file,
    then erases the rest and answers Core's request."""
    scenario.hire_key = scenario.people.newcomer("usr_leaver", "پرستو کاظمی", phone=True)
    hire, contract_id = await scenario.signed_hire()
    person = scenario.people.person(scenario.hire_key)
    async with system_session(scenario.app.state.sessionmaker) as session:
        row = await session.get(NewHire, hire["id"])
        assert row is not None
        grant_id = row.consent_grant_id
    dsr_id = scenario.core.request_dsr(person, "delete")
    runtime = scenario.app.state.runtime
    for event in (
        await scenario.core_event("core.consent.revoked", lambda d: d["grant_id"] == grant_id),
        await scenario.core_event("core.user.deleted", lambda d: d["user_id"] == person.sub),
        await scenario.core_event(
            "core.dsr.requested", lambda d: d["dsr_id"] == dsr_id and d["kind"] == "delete"
        ),
    ):
        assert await handle(runtime, HANDLERS, event)
    async with system_session(scenario.app.state.sessionmaker) as session:
        for request in (dsr_id, f"{privacy.ACCOUNT_DELETED}{person.sub}"):
            record = await session.get(DsrRecord, request)
            assert record is not None
            assert record.status == "scheduled"  # still employed: HR gets 7 days to export
    assert len(scenario.notified("usr_hr", "erasure_scheduled")) == 1
    async with system_session(scenario.app.state.sessionmaker) as session:
        assert await privacy.finish_scheduled_dsr(session, scenario.runtime(days_ahead=6)) == 0
    async with system_session(scenario.app.state.sessionmaker) as session:
        assert await privacy.finish_scheduled_dsr(session, scenario.runtime(days_ahead=8)) == 2
        assert await session.get(PersonalInfo, hire["id"]) is None
        contract = await session.get(Contract, contract_id)
        assert contract is not None
        assert contract.status == "completed"  # legal hold
        record = await session.get(DsrRecord, dsr_id)
        assert record is not None
        assert record.status == "completed"
        assert any(i.get("retained") for i in record.summary["items"])


async def test_withdrawn_people_are_erased_after_thirty_days(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    await scenario.ok("POST", f"/v1/new-hires/{hire['id']}/withdraw", json={"reason": "no_show"})
    from pazira_api.jobs.retention import job

    assert await job(jobs_ctx(scenario)) == 0  # not yet
    async with tenant_session(scenario.app.state.sessionmaker, scenario.org()) as session:
        old = (scenario.runtime(days_ahead=-31).clock()).isoformat()
        await session.execute(
            update(NewHire).values(
                withdrawal={
                    "reason": "no_show",
                    "at": old,
                    "by": scenario.uid("usr_hr"),
                    "note_present": False,
                }
            )
        )
    assert await job(jobs_ctx(scenario)) >= 1
    assert (await scenario.client.get(f"/v1/new-hires/{hire['id']}")).status_code == 404


async def test_consent_withdrawal_and_portal_data_requests(
    scenario: Any, platform: HttpPlatform
) -> None:
    hire, _ = await scenario.signed_hire()
    scenario.new_hire()
    exported = await scenario.ok("POST", "/v1/portal/data-request", json={"kind": "export"})
    data = await scenario.client.get(exported["url"].replace("https://pazira.resana.ai", ""))
    assert data.status_code == 200
    assert "personal_info.json" in zipfile.ZipFile(io.BytesIO(data.content)).namelist()
    erase = await scenario.ok("POST", "/v1/portal/data-request", json={"kind": "erase"})
    assert erase["retained"] == ["signed_contract"]
    assert scenario.notified("usr_hr", "erasure_requested")
    scenario.hr()
    detail = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}")
    assert detail["consented_at"] is not None
    async with system_session(scenario.app.state.sessionmaker) as session:
        row = await session.get(NewHire, hire["id"])
        assert row is not None
        grant_id = str(row.consent_grant_id)
    # the grant is withdrawn in Core (its grants API: Core has no page yet where the person
    # withdraws a product's grant themselves), and Core tells Pazira
    await platform.revoke_grant(grant_id, org_id=scenario.org())
    revoked = await scenario.core_event("core.consent.revoked", lambda d: d["grant_id"] == grant_id)
    assert await handle(scenario.app.state.runtime, HANDLERS, revoked)
    scenario.new_hire()
    blocked = await scenario.client.get("/v1/portal/documents")
    assert blocked.json()["code"] == "consent_required"
    scenario.hr()
    assert (await scenario.ok("GET", f"/v1/new-hires/{hire['id']}"))["consented_at"] is None


async def test_personnel_file_and_async_exports(scenario: Any, as_user: Callable[..., Any]) -> None:
    hire, _ = await scenario.signed_hire()
    response = await scenario.client.get(f"/v1/new-hires/{hire['id']}/export")
    assert response.status_code == 200
    files = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
    assert {"new_hire.json", "personal_info.json", "tasks.csv", "manifest.json"} <= set(files)
    masked = zipfile.ZipFile(io.BytesIO(response.content)).read("personal_info.json").decode()
    assert NATIONAL_ID not in masked
    sensitive = await scenario.client.get(
        f"/v1/new-hires/{hire['id']}/export", params={"include_sensitive": "true"}
    )
    assert sensitive.status_code == 403
    as_user("usr_reader")
    no_reason = await scenario.client.get(
        f"/v1/new-hires/{hire['id']}/export", params={"include_sensitive": "true"}
    )
    assert no_reason.status_code == 422
    full = await scenario.client.get(
        f"/v1/new-hires/{hire['id']}/export",
        params={"include_sensitive": "true", "reason": "بایگانی پرونده‌ی پرسنلی"},
    )
    assert full.status_code == 200
    assert (
        NATIONAL_ID in zipfile.ZipFile(io.BytesIO(full.content)).read("personal_info.json").decode()
    )
    scenario.hr()
    job = await scenario.ok(
        "POST",
        "/v1/exports",
        202,
        json={"kind": "bulk_personnel_files", "new_hire_ids": [hire["id"]]},
    )
    report = await scenario.ok(
        "POST", "/v1/exports", 202, json={"kind": "report", "report_name": "overview"}
    )
    third = await scenario.client.post(
        "/v1/exports", json={"kind": "report", "report_name": "tasks"}
    )
    assert third.status_code == 429  # two at a time
    counts = await journeys.run_housekeeping(scenario.app.state.runtime)
    assert counts["exports"] == 2
    done = await scenario.ok("GET", f"/v1/exports/{job['id']}")
    assert done["status"] == "completed"
    file = await scenario.client.get(
        done["download"]["url"].replace("https://pazira.resana.ai", "")
    )
    assert file.status_code == 200
    csv = await scenario.ok("GET", f"/v1/exports/{report['id']}")
    assert csv["download"]["url"]
    as_user("usr_admin")
    assert (await scenario.client.get(f"/v1/exports/{job['id']}")).status_code == 404
    from pazira_api.jobs.purge_exports import job as purge

    assert await purge(jobs_ctx(scenario)) == 0
    async with tenant_session(scenario.app.state.sessionmaker, scenario.org()) as session:
        from pazira_api.models import ExportJob

        await session.execute(
            update(ExportJob).values(expires_at=scenario.runtime(days_ahead=-2).clock())
        )
    assert await purge(jobs_ctx(scenario)) == 2


async def test_reports_for_hr_and_managers(scenario: Any, as_user: Callable[..., Any]) -> None:
    hire, _ = await scenario.signed_hire()
    for name in ("overview", "readiness", "tasks", "probation", "contracts", "documents"):
        report = await scenario.ok("GET", f"/v1/reports/{name}")
        assert report["name"] == name
    overview = await scenario.ok("GET", "/v1/reports/overview")
    assert overview["by_status"] == {"preboarding": 1}
    contracts = await scenario.ok("GET", "/v1/reports/contracts")
    assert contracts["methods"] == {"otp": 2}
    as_user("usr_manager")
    team = await scenario.ok("GET", "/v1/reports/readiness")
    assert [r["new_hire_id"] for r in team["rows"]] == [hire["id"]]
    assert (await scenario.client.get("/v1/reports/documents")).status_code == 403
    assert (await scenario.client.get("/v1/reports/nope")).status_code == 404


async def test_jobs_usage_documents_and_signatories(scenario: Any, platform: HttpPlatform) -> None:
    await scenario.signed_hire()
    from pazira_api.jobs import expire_offers, purge_documents, signatory_expiry, usage_report

    async with tenant_session(scenario.app.state.sessionmaker, scenario.org()) as session:
        await session.execute(
            update(NewHire).values(invited_at=scenario.runtime(days_ahead=-1).clock())
        )
        from pazira_api.models import Signatory

        await session.execute(
            update(Signatory).values(valid_until=(scenario.runtime(days_ahead=10).clock()).date())
        )
        await session.execute(
            update(Document).values(purge_at=scenario.runtime(days_ahead=-1).clock())
        )
    ctx = jobs_ctx(scenario)
    before = (await platform.entitlements(scenario.org())).usage.get("new_hire", 0)
    assert await usage_report.job(ctx) == 1
    assert await usage_report.job(ctx) == 0  # once per day
    # Core's billing counted yesterday's new hire for this period
    assert (await platform.entitlements(scenario.org())).usage.get("new_hire", 0) == before + 1
    assert await signatory_expiry.job(ctx) == 1
    assert await signatory_expiry.job(ctx) == 0
    assert scenario.notified("usr_hr", "signatory_expiring")  # HR, who onboards the hires
    assert await purge_documents.job(ctx) == 4
    assert await expire_offers.job(ctx) == 0
    async with system_session(scenario.app.state.sessionmaker) as session:
        statuses = {d.status for d in (await session.scalars(select(Document))).all()}
    assert statuses == {"purged"}


async def test_settings_and_webhooks(
    scenario: Any, as_user: Callable[..., Any], receiver: Any
) -> None:
    await scenario.setup_org()
    scenario.hr()
    employer = await scenario.ok("GET", "/v1/settings/employer")
    assert employer["insurance_task_due_day"] == 15
    signing = await scenario.ok(
        "PUT", "/v1/settings/signing", json={"methods": ["otp"], "signing_deadline_days": 5}
    )
    assert signing["signing_deadline_days"] == 5
    retention = await scenario.client.put("/v1/settings/retention", json={})
    assert retention.status_code == 403  # owner/admin only
    reminders = await scenario.ok(
        "PUT",
        "/v1/settings/reminders",
        json={"task_offsets": [-2, 0], "doc_reminder_days": [2], "channels": ["email"]},
    )
    assert reminders["task_offsets"] == [-2, 0]
    unbounded = await scenario.client.put(
        "/v1/settings/reminders",
        json={"task_offsets": [-(10**12)], "doc_reminder_days": [10**12], "channels": ["email"]},
    )
    assert unbounded.status_code == 422  # they move dates: kept within what a calendar can count
    for section in ("probation", "check-ins", "portal"):
        assert (await scenario.ok("GET", f"/v1/settings/{section}"))["section"]
    await scenario.ok("PUT", "/v1/settings/portal", json={"welcome_fa": "خوش آمدید"})
    docs = await scenario.ok("GET", "/v1/settings/documents")
    assert {d["kind"] for d in docs["items"]} >= {"criminal_record_certificate"}
    unjustified = await scenario.client.put(
        "/v1/settings/documents",
        json={"items": [{"kind": "criminal_record_certificate", "enabled": True}]},
    )
    assert unjustified.status_code == 422
    assert unjustified.json()["code"] == "justification_required"
    new_kind = await scenario.client.put(
        "/v1/settings/documents",
        json={"items": [{"kind": "work_permit", "sensitivity": "high", "justification": None}]},
    )
    assert new_kind.status_code == 422
    assert new_kind.json()["code"] == "justification_required"
    justified = await scenario.ok(
        "PUT",
        "/v1/settings/documents",
        json={
            "items": [
                {
                    "kind": "criminal_record_certificate",
                    "enabled": True,
                    "justification": "شغل صندوق‌دار؛ شرط صریح آفر",
                }
            ]
        },
    )
    crc = next(d for d in justified["items"] if d["kind"] == "criminal_record_certificate")
    assert crc["enabled"]
    assert not crc["extraction_allowed"]
    holidays = await scenario.ok(
        "PUT",
        "/v1/settings/holidays",
        json={"items": [{"date": scenario.start_date(5), "title": "تعطیلی سازمان"}]},
    )
    assert any(h["kind"] == "org" for h in holidays["items"])
    too_many = await scenario.client.put(
        "/v1/settings/sensitive-readers", json={"user_ids": ["a", "b", "c", "d"]}
    )
    assert too_many.status_code == 422
    assert (await scenario.client.get("/v1/webhooks")).status_code == 403
    as_user("usr_admin")
    plain = await scenario.client.post(
        "/v1/webhooks",
        json={
            "url": receiver.url.replace("https://", "http://"),
            "events": ["pazira.task.assigned"],
        },
    )
    assert plain.status_code == 422  # an HRIS is reached over HTTPS only
    hook = await scenario.ok(
        "POST",
        "/v1/webhooks",
        201,
        json={"url": receiver.url, "events": ["pazira.contract.signed"]},
    )
    assert (await scenario.ok("GET", f"/v1/webhooks/{hook['id']}"))["url"] == receiver.url
    await scenario.ok(
        "PATCH", f"/v1/webhooks/{hook['id']}", json={"events": ["pazira.offer.accepted"]}
    )
    test = await scenario.ok("POST", f"/v1/webhooks/{hook['id']}/test")
    assert test["status"] == "delivered"
    headers, _ = receiver.received[-1]
    assert headers.get("resana-signature", "").startswith("t=")
    secret = await scenario.ok("POST", f"/v1/webhooks/{hook['id']}/rotate-secret")
    assert secret["secret"]
    deliveries = (await scenario.ok("GET", f"/v1/webhooks/{hook['id']}/deliveries"))["items"]
    assert [d["status"] for d in deliveries] == ["delivered"]
    assert (await scenario.client.delete(f"/v1/webhooks/{hook['id']}")).status_code == 204
    readers = await scenario.ok("GET", "/v1/settings/sensitive-readers")
    assert readers["user_ids"] == [scenario.uid("usr_reader")]


async def test_ops_sees_metadata_only(scenario: Any, as_user: Callable[..., Any]) -> None:
    hire, _ = await scenario.signed_hire()
    ops = frozenset({"pazira.ops:read", "pazira.ops:write"})
    as_user("usr_ops", org=None, scopes=ops)
    headers = {"X-Ops-Ticket": "OPS-42"}
    state = await scenario.ok("GET", f"/v1/ops/journeys/{hire['id']}", headers=headers)
    assert state["found"]
    assert state["timers"]
    assert "نیلوفر" not in str(state)
    repaired = await scenario.ok("POST", f"/v1/ops/journeys/{hire['id']}/repair", headers=headers)
    assert repaired["tasks_created"] == 0
    sync = await scenario.ok("GET", "/v1/ops/legal-parameters/sync")
    assert sync["sets"]
    one_approver = await scenario.client.put(
        "/v1/ops/legal-parameters/1406",
        headers=headers,
        json={
            "values": {"min_monthly_wage": 1},
            "source_ref": "decree 1406",
            "effective_from": "2027-03-21",
            "approved_by": [scenario.uid("usr_ops"), "legal_a"],  # the caller cannot approve
        },
    )
    assert one_approver.status_code == 422
    entered = await scenario.ok(
        "PUT",
        "/v1/ops/legal-parameters/1406",
        headers=headers,
        json={
            "values": {"min_monthly_wage": 190_000_000},
            "source_ref": "decree 1406",
            "effective_from": "2027-03-21",
            "approved_by": ["legal_a", "legal_b"],
        },
    )
    assert entered["revision"] == 1
    hold = await scenario.ok(
        "POST",
        f"/v1/ops/tenants/{scenario.org()}/legal-hold",
        headers=headers,
        json={"active": True, "approved_by": ["legal_a", "legal_b"], "ticket": "LEGAL-7"},
    )
    assert hold["legal_hold"]
    assert (await scenario.client.get("/v1/ops/dsr/nope")).status_code == 404
    as_user("usr_hr")
    denied = await scenario.client.get(f"/v1/ops/journeys/{hire['id']}", headers=headers)
    assert denied.status_code == 403
    as_user("usr_reader")
    docs = (await scenario.ok("GET", f"/v1/new-hires/{hire['id']}/documents"))["items"]
    held = await scenario.client.delete(
        f"/v1/documents/{docs[0]['id']}", params={"reason": "فایل اشتباه بود"}
    )
    assert held.status_code == 409
    assert held.json()["code"] == "legal_hold_active"


async def test_a_member_who_leaves_hands_tasks_back(scenario: Any) -> None:
    """The organisation's IT person, also a named reader of sensitive data, leaves the
    organisation in Resana: their tasks go back to HR and the owner is told a role holder left."""
    leaving = scenario.people.newcomer(
        "usr_it_leaving", "کیوان اسدی", org="org_test", roles=("pazira_sensitive_reader",)
    )
    await scenario.setup_org(it=leaving, readers=("usr_reader", leaving))
    hire = await scenario.create_hire()
    tasks = (await scenario.client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()
    laptop = next(t for t in tasks["items"] if t["template_task_id"] == "laptop")
    assert laptop["assignee_user_id"] == scenario.uid(leaving)
    person = scenario.people.person(leaving)
    scenario.core.remove_member(scenario.org(), scenario.people.person("usr_admin"), person)
    left = await scenario.core_event(
        "core.member.removed",
        lambda d: d["user_id"] == person.sub and d["org_id"] == scenario.org(),
    )
    assert await handle(scenario.app.state.runtime, HANDLERS, left)
    tasks = (await scenario.client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()
    laptop = next(t for t in tasks["items"] if t["template_task_id"] == "laptop")
    assert laptop["assignee_user_id"] == scenario.uid("usr_hr")
    assert laptop["unassigned_fallback"]
    assert scenario.notified("usr_hr", "task_reassigned")
    assert scenario.notified("usr_admin", "role_holder_left")
    scenario.as_user("usr_admin")
    readers = await scenario.ok("GET", "/v1/settings/sensitive-readers")
    assert readers["user_ids"] == [scenario.uid("usr_reader")]


async def test_a_new_labour_law_pack_is_taken_in(scenario: Any) -> None:
    """Resana operations publish the year's pack again: Core announces it, Pazira snapshots the
    new figures and flags draft contracts for re-validation."""
    from pazira_api.models import LegalParameterSet

    await scenario.setup_org()
    hire = await scenario.create_hire()
    draft = await scenario.contract(hire["id"])
    scenario.people.publish_pack(min_monthly_wage=155_000_000)
    try:
        released = await scenario.core_event(
            "core.reference.released", lambda d: d["kind"] == "labor_law"
        )
        assert await handle(scenario.app.state.runtime, HANDLERS, released)
    finally:
        scenario.people.publish_pack()  # back to the suite's figures
    async with system_session(scenario.app.state.sessionmaker) as session:
        active = (
            await session.scalars(select(LegalParameterSet).where(LegalParameterSet.active))
        ).all()
        assert [s.values["min_monthly_wage"] for s in active] == [155_000_000]
        contract = await session.get(Contract, draft)
        assert contract is not None
        assert contract.needs_revalidation


async def test_an_undeliverable_message_is_counted(scenario: Any) -> None:
    """The invitation SMS cannot be delivered (the number is switched off): Core reports it and
    Pazira counts it for operations; the e-mail still reached the new hire."""
    from prometheus_client import REGISTRY

    def failed_sms() -> float:
        labels = {"channel": "sms", "reason": "permanent"}
        return REGISTRY.get_sample_value("pazira_messages_failed_total", labels) or 0.0

    await scenario.setup_org()
    hire = await scenario.create_hire(mobile=scenario.people.unreachable_mobile())
    before = failed_sms()
    invite = await scenario.ok("POST", f"/v1/new-hires/{hire['id']}/invite", json={})
    failed = await scenario.core_event(
        "core.message.failed",
        lambda d: d["product"] == "pazira" and d["org_id"] == scenario.org(),
    )
    assert await handle(scenario.app.state.runtime, HANDLERS, failed)
    assert failed_sms() == before + 1
    code = invite["portal_link"].rsplit("/", 1)[1]
    email = scenario.people.person("usr_niloofar").email
    assert scenario.core.mail_to(email, after=scenario.started, pattern=f"({re.escape(code)})")
