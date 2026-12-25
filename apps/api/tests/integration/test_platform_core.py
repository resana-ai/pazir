"""Pazira's Core client against the real Resana Core of the suite: every Platform API call Pazira
makes, with the ``pazira-api`` service account of ``deploy/resana/product.yaml`` and the scopes
Core grants it."""

import secrets
import time
from datetime import date
from typing import Any

import httpx
import pytest

from pazira_api.domain.calendar import tehran_today
from pazira_api.errors import Problem
from pazira_api.platform.http import HttpPlatform
from pazira_api.platform.models import Notification, Recipient
from pazira_common.jalali import to_gregorian, to_jalali

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Count 0/Kids[]>>"
    b"endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
)


async def test_people_and_their_organisations(platform: HttpPlatform, people: Any) -> None:
    org = people.org("org_test")
    hr = await platform.get_user(people.uid("usr_hr"))
    assert hr.name == "سارا محمدی"
    assert hr.email == people.person("usr_hr").email
    assert [o.id for o in hr.orgs] == [org]
    assert hr.phone is None  # no verified mobile

    signatory = await platform.get_user(f"user:{people.uid('usr_ceo')}")
    assert signatory.phone == people.phone("usr_ceo")  # verified in Resana, so it counts

    new_hire = await platform.get_user(people.uid("usr_niloofar"))
    assert new_hire.orgs == []
    assert new_hire.phone == people.phone("usr_niloofar")

    with pytest.raises(Problem) as unknown:
        await platform.get_user("usr_" + secrets.token_hex(8))
    assert unknown.value.status == 404

    members = {m.user_id: m for m in await platform.org_members(org)}
    assert members[people.uid("usr_admin")].role == "owner"
    assert members[people.uid("usr_hr")].role == "employee"
    assert people.uid("usr_other") not in members
    with pytest.raises(Problem) as elsewhere:
        await platform.org_members("org_" + secrets.token_hex(8))
    assert elsewhere.value.status == 404


async def test_relations_come_from_core(platform: HttpPlatform, people: Any) -> None:
    org = f"org:{people.org('org_test')}"

    async def holds(key: str, relation: str) -> bool:
        return await platform.authz_check(
            subject=f"user:{people.uid(key)}", relation=relation, object=org
        )

    assert await holds("usr_hr", "pazira_people_ops")  # product role given in Resana
    assert await holds("usr_hr", "member")
    assert not await holds("usr_hr", "admin")
    assert await holds("usr_admin", "admin")  # the owner is an admin too
    assert not await holds("usr_member", "pazira_people_ops")
    assert not await holds("usr_other", "member")

    buddy = f"user:{people.uid('usr_buddy')}"
    await platform.authz_write(subject=buddy, relation="pazira_sensitive_reader", object=org)
    assert await platform.authz_check(subject=buddy, relation="pazira_sensitive_reader", object=org)
    await platform.authz_delete(subject=buddy, relation="pazira_sensitive_reader", object=org)
    assert not await platform.authz_check(
        subject=buddy, relation="pazira_sensitive_reader", object=org
    )


async def test_signing_codes_are_texted_and_checked_by_core(
    platform: HttpPlatform, people: Any, core: Any
) -> None:
    phone = people.phone("usr_niloofar")
    asked = time.time()
    challenge = await platform.send_otp(
        destination=phone, purpose="contract_sign", binding="ctr_1:sha"
    )
    assert challenge.destination_masked
    assert challenge.destination_masked != phone
    code = core.sms_code(phone, after=asked)
    assert (
        await platform.verify_otp(
            otp_id=challenge.id, code="000000" if code != "000000" else "111111"
        )
        is None
    )
    proof = await platform.verify_otp(otp_id=challenge.id, code=code)
    assert proof  # Core's step-up token, bound to the contract hash
    assert await platform.verify_otp(otp_id="otp_" + secrets.token_hex(8), code=code) is None


async def test_notifications_are_rendered_from_the_manifest(
    platform: HttpPlatform, people: Any, core: Any
) -> None:
    org = people.org("org_test")
    key = secrets.token_hex(6)
    sent = await platform.notify(
        Notification(
            recipient=Recipient(user_id=people.uid("usr_manager")),
            template="pazira.task_assigned",
            data={
                "task_title": f"تحویل لپ‌تاپ {key}",
                "new_hire_name": "نیلوفر رضایی",
                "due_date": "۱۴۰۵/۱۰/۰۱",
                "link": "/tasks",
            },
            org_id=org,
            respect_quiet_hours=False,
            idempotency_key=f"test:{key}",
        )
    )
    assert sent
    again = await platform.notify(
        Notification(
            recipient=Recipient(user_id=people.uid("usr_manager")),
            template="pazira.task_assigned",
            data={
                "task_title": f"تحویل لپ‌تاپ {key}",
                "new_hire_name": "نیلوفر رضایی",
                "due_date": "۱۴۰۵/۱۰/۰۱",
                "link": "/tasks",
            },
            org_id=org,
            respect_quiet_hours=False,
            idempotency_key=f"test:{key}",
        )
    )
    assert again == sent  # one notification per key
    bell = [n for n in core.notifications(people.person("usr_manager"), org) if n["id"] == sent]
    assert len(bell) == 1
    assert bell[0]["kind"] == "pazira.task_assigned"
    assert bell[0]["title"] == f"کار تازه: تحویل لپ‌تاپ {key}"
    assert (
        bell[0]["body"]
        == f"«تحویل لپ‌تاپ {key}» برای نیلوفر رضایی به شما سپرده شد؛ مهلت: ۱۴۰۵/۱۰/۰۱."
    )
    assert bell[0]["link"] == "/tasks"

    # someone without a Resana account, by SMS: Core renders the same template and texts it
    phone = "+98912" + str(secrets.randbelow(10**7)).zfill(7)
    asked = time.time()
    await platform.notify(
        Notification(
            recipient=Recipient(phone=phone),
            template="pazira.portal_invite",
            data={"company": "شرکت آزمایشی", "link": "https://pazira.example/welcome/x"},
            channels=["sms"],
            org_id=org,
            respect_quiet_hours=False,
        )
    )
    text = core.wait_sms(phone, after=asked, contains="https://pazira.example/welcome/x")
    assert "شرکت آزمایشی" in text

    with pytest.raises(Problem) as stranger:
        await platform.notify(
            Notification(
                recipient=Recipient(user_id="usr_" + secrets.token_hex(8)),
                template="pazira.task_assigned",
                org_id=org,
            )
        )
    assert stranger.value.status == 404


async def test_files_and_documents(platform: HttpPlatform, people: Any) -> None:
    org = people.org("org_test")
    stored = await platform.upload_file(
        content=PDF,
        filename="offer.pdf",
        content_type="application/pdf",
        purpose="pazira.offer",
        org_id=org,
    )
    assert stored.scan in {"clean", "pending"}
    assert await platform.download_file(stored.file_id) == PDF
    url = await platform.file_url(stored.file_id, ttl_seconds=60)
    assert url.startswith("http://localhost:")  # a browser's link stays on the public origin
    async with httpx.AsyncClient() as http:
        assert (await http.get(url)).content == PDF
    await platform.delete_file(stored.file_id)
    with pytest.raises(Problem) as gone:
        await platform.download_file(stored.file_id)
    assert gone.value.status == 404

    file_id = await platform.render_document(
        template="pazira.certificate",
        data={"title": "گواهی امضا", "lines": ["قرارداد ctr_1", "امضای الکترونیکی ساده"]},
    )
    rendered = await platform.download_file(file_id)
    assert rendered.startswith(b"%PDF")
    parsed = await platform.parse_document(
        file_id=file_id, kind="pazira.national_id_card", retain=False
    )
    assert parsed["status"] in {"parsed", "failed"}
    assert parsed["kind"] == "pazira.national_id_card"
    with pytest.raises(Problem):
        await platform.download_file(file_id)  # not retained


async def test_consent_grants_and_data_requests(platform: HttpPlatform, people: Any) -> None:
    org = people.org("org_test")
    new_hire = people.uid("usr_niloofar")
    grant = await platform.create_grant(
        subject=new_hire, org_id=org, purpose="pazira.onboarding", data=["profile", "documents"]
    )
    assert grant.startswith("grt_") or grant
    await platform.revoke_grant(grant, org_id=org)
    with pytest.raises(Problem) as unknown:
        await platform.report_dsr_result(dsr_id="dsr_" + secrets.token_hex(8), status="completed")
    assert unknown.value.status in {404, 503}


async def test_plans_usage_and_products(platform: HttpPlatform, people: Any, plan: Any) -> None:
    org = people.org("org_test")
    enterprise = await platform.entitlements(org)
    assert enterprise.plan == "enterprise"
    assert enterprise.limit("new_hires_per_month") == -1  # no cap
    assert enterprise.has("reports_full")
    plan("pazira-free")
    free = await platform.entitlements(org)
    assert free.plan == "free"
    assert free.limit("new_hires_per_year") == 2
    assert free.limit("webhooks") == 0
    assert not free.has("api")
    await platform.report_usage(
        org_id=org, metric="new_hire", quantity=1, idempotency_key=secrets.token_hex(8)
    )
    assert "pazira" in await platform.active_products(org)
    with pytest.raises(Problem) as unknown:
        await platform.entitlements("org_" + secrets.token_hex(4))
    assert unknown.value.status == 404


async def test_labour_law_pack_and_holidays(platform: HttpPlatform) -> None:
    today = tehran_today()
    pack = await platform.labor_law_pack(as_of=today)
    assert pack is not None
    year = to_jalali(today).year
    assert pack["year"] == year
    assert pack["values"]["max_probation_months"] == 3
    assert pack["effective_from"] == to_gregorian(year, 1, 1).isoformat()
    assert await platform.labor_law_pack(as_of=date(2001, 1, 1)) is None

    holidays = await platform.official_holidays(year=year)
    assert holidays
    assert all(to_jalali(date.fromisoformat(h["date"])).year == year for h in holidays)
    nowruz = to_gregorian(year, 1, 1).isoformat()
    assert any(h["date"] == nowruz and h["title"] for h in holidays)


async def test_hires_other_products_recorded(
    platform: HttpPlatform, people: Any, core: Any
) -> None:
    """Fori records a hire in Core; Pazira reads it once the person agreed to Pazira using it."""
    org = people.org("org_test")
    owner = people.person("usr_admin")
    core.set_installed(org, owner, installed=True, product="fori")
    fori = {"Authorization": f"Bearer {core.service_token('fori-api', 'platform')}"}
    ref = "hire_" + secrets.token_hex(6)
    async with httpx.AsyncClient(base_url=core.platform_url, headers=fori) as http:
        recorded = await http.put(
            f"/hires/{ref}",
            headers={"X-Resana-Org": org},
            json={
                "name": "امید توکلی",
                "mobile": "+989121234567",
                "position_title": "انباردار",
                "start_date": "2026-12-20",
                "department": "انبار مرکزی",
                "employment_type": "seasonal",
            },
        )
        assert recorded.status_code == 200, recorded.text
        assert await platform.fetch_hire(product="fori", ref_id=ref, org_id=org) is None
        agreed = await http.post(
            "/grants",
            headers={"X-Resana-Org": org, "Idempotency-Key": secrets.token_hex(8)},
            json={
                "subject": f"hire:fori:{ref}",
                "contact": "+989121234567",
                "purpose": "pazira.onboarding",
                "org_id": org,
            },
        )
        assert agreed.status_code == 201, agreed.text
    hire = await platform.fetch_hire(product="fori", ref_id=ref, org_id=org)
    assert hire is not None
    assert hire["name"] == "امید توکلی"
    assert hire["position_title"] == "انباردار"
    assert (hire["department"], hire["employment_type"]) == ("انبار مرکزی", "seasonal")
    assert await platform.fetch_hire(product="fori", ref_id="nope", org_id=org) is None


async def test_agent_policy_and_approvals(platform: HttpPlatform, people: Any) -> None:
    """Core decides from the tool classes of Pazira's manifest (``tools:``)."""
    org = people.org("org_test")
    subject = people.uid("usr_hr")

    async def decide(tool: str) -> str:
        return await platform.policy_check(
            agent="pazira",
            on_behalf_of=subject,
            action=f"pazira.{tool}",
            org_id=org,
            arguments={},
            run_id=None,
        )

    assert await decide("get_onboarding_status") == "allow"  # read
    assert await decide("complete_probation_review") == "approval"  # critical: always a person
    assert await decide("send_contract_for_signature") == "approval"  # outward
    approval = await platform.request_approval(
        agent="pazira",
        on_behalf_of=subject,
        action="pazira.send_contract_for_signature",
        payload={"contract_id": "ctr_1", "idempotency_key": secrets.token_hex(8)},
        org_id=org,
    )
    assert approval.startswith("apr_") or approval


async def test_customer_webhooks(platform: HttpPlatform, people: Any, receiver: Any) -> None:
    org = people.org("org_test")
    created = await platform.webhook_create(
        org_id=org, url=receiver.url, events=["pazira.contract.signed"]
    )
    assert created.active
    listed = await platform.webhooks_list(org_id=org)
    assert created.id in {w.id for w in listed}
    updated = await platform.webhook_update(
        org_id=org,
        webhook_id=created.id,
        url=None,
        events=["pazira.contract.signed", "pazira.onboarding.completed"],
    )
    assert set(updated.events) == {"pazira.contract.signed", "pazira.onboarding.completed"}
    with pytest.raises(Problem):  # only events Pazira publishes
        await platform.webhook_create(org_id=org, url=receiver.url, events=["kadr.candidate.hired"])

    delivery = await platform.webhook_test(org_id=org, webhook_id=created.id)
    assert delivery.status == "delivered"
    assert delivery.last_status_code == 204
    headers, _ = receiver.received[-1]
    assert any("signature" in name for name in headers)
    assert await platform.webhook_rotate_secret(org_id=org, webhook_id=created.id)
    assert [d.id for d in await platform.webhook_deliveries(org_id=org, webhook_id=created.id)]
    await platform.webhook_delete(org_id=org, webhook_id=created.id)
    assert created.id not in {w.id for w in await platform.webhooks_list(org_id=org)}

    with pytest.raises(Problem) as unknown:
        await platform.webhooks_list(org_id="org_" + secrets.token_hex(4))
    assert unknown.value.status == 404
