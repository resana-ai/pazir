"""Contracts beyond the happy path: locked codes, mobile mismatch, change requests and decline,
reminders, wet-ink scans, replacing a signed contract, bulk send, signatory authority and the
problems that list the rules a contract breaks."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from pazira_api.db import system_session, tenant_session
from pazira_api.domain.calendar import tehran_today
from pazira_api.errors import ProblemDetail, RuleViolation
from pazira_api.models import Contract, Signatory, SignatureChallenge
from pazira_api.services import journeys

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def ready_hire(scenario: Any) -> dict[str, Any]:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    await scenario.invite_and_claim(hire["id"])
    await scenario.consent_and_profile()
    return hire  # type: ignore[no-any-return]


async def test_five_wrong_codes_lock_the_challenge(scenario: Any) -> None:
    hire = await ready_hire(scenario)
    contract_id, sha = await scenario.approved_and_sent(hire["id"])
    challenge_id, code = await scenario.employee_challenge(contract_id, sha)
    body = {
        "contract_id": contract_id,
        "challenge_id": challenge_id,
        "code": "000000" if code != "000000" else "111111",
        "document_sha256": sha,
    }
    remaining = []
    for _ in range(5):
        wrong = await scenario.client.post("/v1/portal/contract/sign", json=body)
        assert wrong.status_code == 422
        remaining.append(wrong.json()["attempts_remaining"])
    assert remaining == [4, 3, 2, 1, 0]
    # the texted code no longer works either
    locked = await scenario.client.post("/v1/portal/contract/sign", json={**body, "code": code})
    assert locked.status_code == 410
    assert locked.json()["code"] == "otp_expired"
    async with system_session(scenario.app.state.sessionmaker) as session:
        row = await session.get(SignatureChallenge, challenge_id)
        assert row is not None
        assert (row.status, row.attempts) == ("locked", 5)
    fresh_id, fresh_code = await scenario.employee_challenge(contract_id, sha)
    signed = await scenario.ok(
        "POST",
        "/v1/portal/contract/sign",
        json={**body, "challenge_id": fresh_id, "code": fresh_code},
    )
    assert signed["status"] == "employee_signed"
    many = [
        await scenario.client.post(
            "/v1/portal/contract/challenge",
            json={"contract_id": contract_id, "document_sha256": sha, "viewed_to_end": True},
        )
        for _ in range(2)
    ]
    assert [r.status_code for r in many] == [409, 409]  # not waiting for the employee any more


async def test_codes_are_rate_limited(scenario: Any) -> None:
    hire = await ready_hire(scenario)
    contract_id, sha = await scenario.approved_and_sent(hire["id"])
    scenario.new_hire()
    body = {"contract_id": contract_id, "document_sha256": sha, "viewed_to_end": True}
    statuses = [
        (await scenario.client.post("/v1/portal/contract/challenge", json=body)).status_code
        for _ in range(4)
    ]
    assert statuses == [200, 200, 200, 429]


async def test_mobile_mismatch_stops_the_claim(scenario: Any) -> None:
    await scenario.setup_org()
    # HR typed another mobile than the one verified in the new hire's Resana account
    hire = await scenario.create_hire(mobile=scenario.people.random_mobile())
    scenario.hr()
    invite = await scenario.ok("POST", f"/v1/new-hires/{hire['id']}/invite", json={})
    scenario.new_hire()
    response = await scenario.client.post(
        "/v1/portal/claim", json={"code": invite["portal_link"].rsplit("/", 1)[1]}
    )
    assert response.status_code == 409
    assert response.json()["code"] == "mobile_mismatch"
    invalid = await scenario.client.post("/v1/portal/claim", json={"code": "not-a-real-code"})
    assert invalid.status_code == 410
    assert invalid.json()["code"] == "invite_invalid"
    unclaimed = await scenario.client.get("/v1/portal/me")
    assert unclaimed.status_code == 404


async def test_change_request_decline_and_replacement(scenario: Any) -> None:
    hire = await ready_hire(scenario)
    contract_id, _ = await scenario.approved_and_sent(hire["id"])
    scenario.new_hire()
    asked = await scenario.ok(
        "POST",
        "/v1/portal/contract/change-request",
        201,
        json={
            "contract_id": contract_id,
            "kind": "request_change",
            "message": "ساعت کاری ۴۰ ساعت توافق شده بود",
        },
    )
    assert asked["kind"] == "request_change"
    scenario.hr()
    requests = await scenario.ok("GET", f"/v1/contracts/{contract_id}/change-requests")
    assert requests["items"][0]["message"] == "ساعت کاری ۴۰ ساعت توافق شده بود"
    replaced = await scenario.ok(
        "POST",
        f"/v1/contracts/{contract_id}/void",
        json={"reason": "اصلاح ساعت کار", "replace": True},
    )
    assert replaced["contract"]["status"] == "voided"
    new_id = replaced["replacement"]["id"]
    etag = (await scenario.client.get(f"/v1/contracts/{new_id}")).headers["etag"]
    patched = await scenario.ok(
        "PATCH",
        f"/v1/contracts/{new_id}",
        json={"variables": {"weekly_hours": 40}},
        headers={"If-Match": etag},
    )
    assert patched["contract"]["variables"]["weekly_hours"] == 40
    await scenario.ok("POST", f"/v1/contracts/{new_id}/approve")
    await scenario.ok("POST", f"/v1/contracts/{new_id}/send", json={})
    scenario.new_hire()
    declined = await scenario.ok(
        "POST",
        "/v1/portal/contract/change-request",
        201,
        json={"contract_id": new_id, "kind": "decline"},
    )
    assert declined["kind"] == "decline"
    scenario.hr()
    assert (await scenario.ok("GET", f"/v1/contracts/{new_id}"))["status"] == "declined"
    assert scenario.notified("usr_hr", "contract_change_requested")
    assert scenario.notified("usr_hr", "contract_declined")


async def test_reminders_once_a_day_and_scheduled(scenario: Any) -> None:
    hire = await ready_hire(scenario)
    contract_id, _ = await scenario.approved_and_sent(hire["id"])
    reminded = await scenario.ok("POST", f"/v1/contracts/{contract_id}/remind")
    assert reminded["reminded"] == "employee"
    again = await scenario.client.post(f"/v1/contracts/{contract_id}/remind")
    assert again.status_code == 429
    from pazira_api.jobs import JobContext
    from pazira_api.jobs.signing_reminders import job

    state = scenario.app.state
    waiting = "قرارداد شما برای حسابدار ارشد منتظر امضاست"
    assert len(scenario.texts(scenario.mobile, waiting)) == 1
    async with tenant_session(state.sessionmaker, scenario.org()) as session:
        await session.execute(
            update(Contract).values(
                sent_at=Contract.sent_at - timedelta(hours=80),
                signing_deadline=tehran_today() - timedelta(days=1),
            )
        )
    handled = await job(JobContext(state.settings, state.sessionmaker, state.platform))
    assert handled == 3  # 24h and 72h reminders, then HR is told the deadline passed
    assert len(scenario.texts(scenario.mobile, waiting, at_least=3)) == 3
    assert scenario.notified("usr_hr", "contract_deadline_passed")
    assert await job(JobContext(state.settings, state.sessionmaker, state.platform)) == 0
    scenario.hr()
    overdue = await scenario.ok("GET", "/v1/contracts", params={"signing_overdue": "true"})
    assert [c["id"] for c in overdue["items"]] == [contract_id]


async def test_wet_ink_scan_completes_and_signed_contracts_are_replaced(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire = await ready_hire(scenario)
    scenario.as_user("usr_admin")
    await scenario.ok("PUT", "/v1/settings/signing", json={"methods": ["otp", "wet_ink_upload"]})
    contract_id, _ = await scenario.approved_and_sent(hire["id"])
    scan = await scenario.client.post(
        f"/v1/contracts/{contract_id}/wet-ink",
        files={"file": ("scan.pdf", b"%PDF-1.4 signed on paper", "application/pdf")},
    )
    assert scan.status_code == 200, scan.text
    assert scan.json()["status"] == "completed"
    trail = await scenario.ok("GET", f"/v1/contracts/{contract_id}/audit-trail")
    assert {s["method"] for s in trail["signatures"]} == {"wet_ink_upload"}
    assert trail["chain_valid"]
    signed = await scenario.events("pazira.contract.signed")
    assert signed[-1]["data"]["signature_method"] == "wet_ink_upload"
    refused = await scenario.client.post(
        f"/v1/contracts/{contract_id}/void", json={"reason": "اشتباه"}
    )
    assert refused.status_code == 409  # a signed contract is only replaced
    replaced = await scenario.ok(
        "POST", f"/v1/contracts/{contract_id}/void", json={"reason": "افزایش مزد", "replace": True}
    )
    new_id = replaced["replacement"]["id"]
    assert replaced["replacement"]["supersedes_id"] == contract_id
    await scenario.ok(
        "PATCH",
        f"/v1/contracts/{new_id}",
        json={"variables": {"monthly_wage": 220_000_000}},
        headers={"If-Match": '"1"'},
    )
    await scenario.ok("POST", f"/v1/contracts/{new_id}/approve")
    sent = await scenario.ok("POST", f"/v1/contracts/{new_id}/send", json={})
    await scenario.employee_signs(new_id, sent["document_sha256"])
    await scenario.employer_signs(new_id, sent["document_sha256"])
    scenario.hr()
    assert (await scenario.ok("GET", f"/v1/contracts/{contract_id}"))["status"] == "superseded"
    events = await scenario.events("pazira.contract.signed")
    assert events[-1]["data"]["supersedes_contract_id"] == contract_id
    certificate = await scenario.ok("GET", f"/v1/contracts/{new_id}/certificate")
    assert certificate["url"]


async def test_signatory_authority_is_checked_at_signing(scenario: Any) -> None:
    hire = await ready_hire(scenario)
    contract_id, sha = await scenario.approved_and_sent(hire["id"])
    await scenario.employee_signs(contract_id, sha)
    async with tenant_session(scenario.app.state.sessionmaker, scenario.org()) as session:
        await session.execute(
            update(Signatory).values(valid_until=tehran_today() - timedelta(days=1))
        )
    scenario.as_user("usr_ceo")
    expired = await scenario.client.post(
        f"/v1/contracts/{contract_id}/countersign/challenge",
        json={"document_sha256": sha, "viewed_to_end": True},
    )
    assert expired.status_code == 403
    assert expired.json()["code"] == "signatory_not_authorized"
    scenario.as_user("usr_manager")
    pending = await scenario.client.get("/v1/signatures/pending")
    assert pending.status_code == 403


async def test_bulk_send_previews_then_sends_each(scenario: Any) -> None:
    await scenario.setup_org()
    client: AsyncClient = scenario.client
    first = await scenario.create_hire()
    second = await scenario.create_hire(mobile="09127778899", name_fa="کاوه مرادی")
    ids = []
    for hire in (first, second):
        contract_id = await scenario.contract(
            hire["id"], father_name="محمد", national_id="0499370899", employee_address="تهران"
        )
        ids.append(contract_id)
    await scenario.ok("POST", f"/v1/contracts/{ids[0]}/approve")
    preview = await scenario.ok(
        "POST", "/v1/contracts/bulk-send", 201, json={"contract_ids": [*ids, "ctr_missing"]}
    )
    assert [p["ok"] for p in preview["preview"]] == [True, False, False]
    assert preview["preview"][1]["errors"] == ["contract_not_approved", "pdf_not_ready"]
    empty = await client.post("/v1/contracts/bulk-send", json={"contract_ids": [""]})
    assert empty.status_code == 422
    wrong = await client.post(
        f"/v1/contracts/bulk-send/{preview['id']}/confirm", json={"preview_sha256": "0" * 64}
    )
    assert wrong.status_code == 409
    confirmed = await scenario.ok(
        "POST",
        f"/v1/contracts/bulk-send/{preview['id']}/confirm",
        json={"preview_sha256": preview["preview_sha256"]},
    )
    assert confirmed["status"] == "queued"
    counts = await journeys.run_housekeeping(scenario.app.state.runtime)
    assert counts["batches"] == 1
    done = await scenario.ok("GET", f"/v1/contracts/bulk-send/{preview['id']}")
    assert [r["status"] for r in done["results"]] == ["sent", "skipped", "skipped"]
    async with system_session(scenario.app.state.sessionmaker) as session:
        sent = (await session.scalars(select(Contract).where(Contract.id == ids[0]))).one()
        assert sent.status == "sent"
        assert sent.bulk_batch_id == preview["id"]


async def test_new_legal_parameters_flag_drafts(scenario: Any, people: Any) -> None:
    """Resana operations publish a revised pack (a higher minimum wage): drafts are re-checked."""
    from pazira_api.jobs import JobContext
    from pazira_api.jobs.legal_params_sync import job

    await scenario.setup_org()
    hire = await scenario.create_hire()
    contract_id = await scenario.contract(hire["id"])
    people.publish_pack(min_monthly_wage=190_000_000)
    try:
        state = scenario.app.state
        assert await job(JobContext(state.settings, state.sessionmaker, state.platform)) >= 1
        scenario.hr()
        flagged = await scenario.ok("GET", f"/v1/contracts/{contract_id}")
        assert flagged["needs_revalidation"]
        validation = await scenario.ok("POST", f"/v1/contracts/{contract_id}/validate")
        assert [e["rule_id"] for e in validation["hr_errors"]] == ["min_wage"]
    finally:
        people.publish_pack()  # the suite's figures again, as a newer revision


async def test_contract_dates_and_probation_stay_in_the_calendar(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    client: AsyncClient = scenario.client
    url = f"/v1/new-hires/{hire['id']}/contracts"
    wage = {"monthly_wage": 180_000_000}
    far = await client.post(
        url,
        json={
            "template_version_id": await scenario.base_version(),
            "variables": {**wage, "start_date": "9999-01-01"},
        },
    )
    assert far.status_code == 422
    assert [(e["rule_id"], e["field"]) for e in far.json()["errors"]] == [
        ("type:start_date", "start_date")
    ]

    # an organisation's version without a cap still cannot end the probation past the calendar
    base = (await scenario.ok("GET", "/v1/base-templates"))["items"]
    temporary = next(t for t in base if t["kind"] == "temporary")
    copy = await scenario.ok(
        "POST", "/v1/contract-templates", 201, json={"base_template_id": temporary["id"]}
    )
    version_id = copy["versions"][0]["id"]
    version = await scenario.ok("GET", f"/v1/template-versions/{version_id}")
    uncapped = [
        {k: v for k, v in f.items() if k != "max"} if f["name"] == "probation_months" else f
        for f in version["variables_schema"]
    ]
    await scenario.ok(
        "PATCH",
        f"/v1/template-versions/{version_id}",
        json={
            "variables_schema": uncapped,
            "rules": [r for r in version["rules"] if r["id"] != "probation_cap"],
        },
        headers={"If-Match": f'"{version["version"]}"'},
    )
    review = f"/v1/template-versions/{version_id}"
    sent = await scenario.ok("POST", f"{review}/submit-review")
    for index, actor in enumerate(("usr_legal", "usr_legal2"), start=1):
        as_user(actor)
        sent = await scenario.ok(
            "POST", f"{review}/approve", json={}, headers={"If-Match": f'"{sent["version"]}"'}
        )
        assert sent["approvals_received"] == index
    assert sent["status"] == "approved"
    scenario.hr()
    endless = await client.post(
        url,
        json={
            "template_version_id": version_id,
            "variables": {**wage, "probation_months": 10**6},
        },
    )
    assert endless.status_code == 422
    assert [e["rule_id"] for e in endless.json()["errors"]] == ["range:probation_months"]


async def test_validation_problems_list_the_broken_rules(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    unpaid = await scenario.client.post(
        f"/v1/new-hires/{hire['id']}/contracts",
        json={"template_version_id": await scenario.base_version()},
    )
    assert unpaid.status_code == 422
    problem = ProblemDetail.model_validate(unpaid.json())
    assert problem.code == "contract_validation_failed"
    assert problem.errors == [
        RuleViolation(
            rule_id="required:monthly_wage",
            severity="error",
            field="monthly_wage",
            message_fa="«مزد ماهانه» لازم است.",
            message_en="“Monthly wage” is required.",
        )
    ]
