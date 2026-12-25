"""The whole path of product doc §2 (س۱–س۲) against PostgreSQL with RLS enforced and the real
Resana Core: register a new hire, contract from a reviewed base template, portal invite and claim
with the same mobile, consent, personal data, HR approval and sending, the employee's and the
signatory's step-up signatures with the codes Core texts them, then documents with extraction and
a named reader's watermarked view."""

from typing import Any

import pytest

from pazira_common.persian import to_persian_digits

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

NATIONAL_ID = "0084575948"
SHEBA = "IR820540102680020817909002"


async def invite_and_claim(scenario: Any, hire_id: str) -> None:
    scenario.hr()
    invite = await scenario.ok("POST", f"/v1/new-hires/{hire_id}/invite", json={})
    code = invite["portal_link"].rsplit("/", 1)[1]
    scenario.new_hire()
    claimed = await scenario.ok("POST", "/v1/portal/claim", json={"code": code})
    assert claimed == {"new_hire_id": hire_id, "consent_required": True}


async def consent_and_profile(scenario: Any) -> None:
    client = scenario.client
    blocked = await client.get("/v1/portal/documents")
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "consent_required"
    me = await scenario.ok("GET", "/v1/portal/me")
    await scenario.ok(
        "POST", "/v1/portal/consent", json={"accepted": True, "version": me["consent"]["version"]}
    )
    profile = {
        "name_on_card": "نیلوفر رضایی",
        "father_name": "علی",
        "national_id": "۰۰۸۴۵۷۵۹۴۸",
        "birth_date": "1999-08-03",
        "address": "اصفهان، خیابان چهارباغ",
        "postal_code": "1193653471",
        "emergency_contact": {"name": "مریم", "phone": "09121234567"},
    }
    saved = await scenario.ok("PUT", "/v1/portal/profile", json=profile)
    assert saved["fields"]["national_id"] == NATIONAL_ID
    bad = await client.put("/v1/portal/bank-account", json={"sheba": "IR820540102680020817909003"})
    assert bad.status_code == 422
    assert bad.json()["code"] == "invalid_identifier"
    bank = await scenario.ok(
        "PUT", "/v1/portal/bank-account", json={"sheba": SHEBA, "holder_name": "نیلوفر"}
    )
    assert bank["bank_name"] == "بانک پارسیان"
    assert bank["sheba_masked"].endswith("9002")


async def test_from_registration_to_countersigned_contract(scenario: Any, as_user: Any) -> None:
    client = scenario.client
    await scenario.setup_org()
    hire = await scenario.create_hire()
    assert hire["status"] == "draft"
    assert hire["mobile_masked"].endswith(scenario.mobile[-4:])
    assert scenario.mobile[-7:-4] not in hire["mobile_masked"]
    assert hire["readiness"] == "blocked"
    # nothing is sent at registration
    assert not scenario.kinds("usr_niloofar", "usr_manager", "usr_it", "usr_buddy")
    assert not scenario.sms(scenario.mobile)
    tasks = (await client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()["items"]
    by_template = {t["template_task_id"]: t for t in tasks}
    assert by_template["laptop"]["assignee_user_id"] == scenario.uid("usr_it")
    assert by_template["first_week_plan"]["assignee_user_id"] == scenario.uid("usr_manager")
    assert not by_template["laptop"]["active"]  # waits for the signed contract

    version_id = await scenario.base_version()
    created = await client.post(
        f"/v1/new-hires/{hire['id']}/contracts",
        json={"template_version_id": version_id, "variables": {"monthly_wage": 180_000_000}},
    )
    assert created.status_code == 201, created.text
    contract_id = created.json()["contract"]["id"]
    assert created.json()["validation"]["missing_personal"] == [
        "employee_address",
        "father_name",
        "national_id",
    ]
    low = await client.post(
        f"/v1/new-hires/{hire['id']}/contracts",
        json={"template_version_id": version_id, "variables": {"monthly_wage": 1_000}},
    )
    assert low.status_code == 422
    assert low.json()["code"] == "contract_validation_failed"
    assert [e["rule_id"] for e in low.json()["errors"]] == ["min_wage"]
    not_ready = await client.post(f"/v1/contracts/{contract_id}/approve")
    assert not_ready.status_code == 422

    await invite_and_claim(scenario, hire["id"])
    await consent_and_profile(scenario)

    scenario.hr()
    approved = await client.post(f"/v1/contracts/{contract_id}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["pdf_status"] == "ready"
    assert "۱۸۰٬۰۰۰٬۰۰۰ ریال" in approved.json()["body_html"]
    sent = await client.post(
        f"/v1/contracts/{contract_id}/send",
        json={"channels": ["sms"], "message": "لطفاً پیش از شروع امضا کنید."},
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["portal_invite"] == "already_claimed"
    sha = sent.json()["document_sha256"]
    assert scenario.texts(scenario.mobile, "لطفاً پیش از شروع امضا کنید.")

    scenario.new_hire()
    view = (await client.get("/v1/portal/contract")).json()
    assert view["document_sha256"] == sha
    assert "نیلوفر رضایی" in view["body_html"]
    unread = await client.post(
        "/v1/portal/contract/challenge",
        json={"contract_id": contract_id, "document_sha256": sha, "viewed_to_end": False},
    )
    assert unread.json()["code"] == "not_viewed_to_end"
    stale = await client.post(
        "/v1/portal/contract/challenge",
        json={"contract_id": contract_id, "document_sha256": "0" * 64, "viewed_to_end": True},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "document_hash_mismatch"
    challenge_id, code = await scenario.employee_challenge(contract_id, sha)
    wrong = await client.post(
        "/v1/portal/contract/sign",
        json={
            "contract_id": contract_id,
            "challenge_id": challenge_id,
            "code": "000000" if code != "000000" else "111111",
            "document_sha256": sha,
        },
    )
    assert wrong.status_code == 422
    assert wrong.json()["attempts_remaining"] == 4
    signed = await client.post(
        "/v1/portal/contract/sign",
        json={
            "contract_id": contract_id,
            "challenge_id": challenge_id,
            "code": to_persian_digits(code),  # typed on a Persian keyboard
            "document_sha256": sha,
        },
    )
    assert signed.status_code == 200, signed.text
    assert signed.json()["status"] == "employee_signed"
    assert signed.json()["next"] == "awaiting_employer_signature"

    as_user("usr_member")
    assert (await client.get(f"/v1/contracts/{contract_id}")).status_code == 404
    as_user("usr_ceo")
    pending = (await client.get("/v1/signatures/pending")).json()["items"]
    assert [p["contract_id"] for p in pending] == [contract_id]
    agent = as_user("usr_ceo", agent=True)
    assert agent.is_agent
    refused = await client.post(
        f"/v1/contracts/{contract_id}/countersign/challenge",
        json={"document_sha256": sha, "viewed_to_end": True},
    )
    assert refused.status_code == 403
    assert refused.json()["code"] == "requires_human"
    done = await scenario.employer_signs(contract_id, sha)
    assert done["status"] == "completed"

    scenario.hr()
    detail = (await client.get(f"/v1/new-hires/{hire['id']}")).json()
    assert detail["status"] == "preboarding"
    assert detail["probation_end_date"] is not None
    trail = (await client.get(f"/v1/contracts/{contract_id}/audit-trail")).json()
    assert trail["chain_valid"]
    assert [s["signer_role"] for s in trail["signatures"]] == ["employee", "employer"]
    tasks = (await client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()["items"]
    assert all(t["active"] for t in tasks)
    events = await scenario.events("pazira.contract.signed")
    assert events[0]["data"]["document_sha256"] == sha
    assert "monthly_wage" not in str(events[0]["data"])
    link = (await client.get(f"/v1/contracts/{contract_id}/pdf")).json()
    pdf = await client.get(link["url"].replace("https://pazira.resana.ai", ""))
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    assert pdf.headers["cache-control"] == "no-store"


async def test_documents_extraction_and_named_reader(scenario: Any, as_user: Any) -> None:
    client = scenario.client
    await scenario.setup_org()
    hire = await scenario.create_hire()
    await invite_and_claim(scenario, hire["id"])
    await consent_and_profile(scenario)
    docs = (await client.get("/v1/portal/documents")).json()["items"]
    assert {d["kind"] for d in docs} == {"national_id_card", "degree", "insurance_history", "photo"}
    card = next(d for d in docs if d["kind"] == "national_id_card")
    # a phone scan: a text layer Core reads, and the image data that makes it big
    content = scenario.pdf(f"national card {NATIONAL_ID} born 1378/05/12", pad=1_300_000)
    started = await client.post(
        "/v1/portal/documents",
        json={
            "document_id": card["id"],
            "filename": "card.pdf",
            "content_type": "application/pdf",
            "size": len(content),
        },
    )
    assert started.status_code == 201, started.text
    upload = started.json()
    assert upload["chunks_total"] > 1
    chunk = upload["chunk_size"]
    for index in reversed(range(upload["chunks_total"])):
        part = content[index * chunk : (index + 1) * chunk]
        sent = await client.put(
            f"/v1/portal/uploads/{upload['upload_id']}/chunks/{index}",
            content=part,
            headers={"content-type": "application/octet-stream"},
        )
        assert sent.status_code == 200, sent.text
    early = await client.post(f"/v1/portal/uploads/{upload['upload_id']}/complete")
    assert early.status_code == 200, early.text
    stored = early.json()
    assert stored["status"] == "uploaded"
    assert stored["extraction"]["fields"]["national_id"] == NATIONAL_ID
    assert stored["mismatch_count"] == 0

    scenario.hr()
    listing = (await client.get(f"/v1/new-hires/{hire['id']}/documents")).json()["items"]
    assert "extraction" not in str([d for d in listing if d["extraction"]])
    hidden = await client.get(f"/v1/documents/{card['id']}/view-url")
    assert hidden.status_code == 403
    assert hidden.json()["code"] == "sensitive_access_denied"
    as_user("usr_admin")  # the owner is not a named reader either
    assert (await client.get(f"/v1/documents/{card['id']}/view-url")).status_code == 403
    as_user("usr_reader")
    link = await client.get(f"/v1/documents/{card['id']}/view-url")
    assert link.status_code == 200, link.text
    assert "مینا رحمانی" in link.json()["watermark"]
    file = await client.get(link.json()["url"].replace("https://pazira.resana.ai", ""))
    assert file.status_code == 200
    assert file.content == content
    assert "x-pazira-watermark" in file.headers
    accepted = await client.post(f"/v1/documents/{card['id']}/review", json={"decision": "accept"})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"
    infected = scenario.infected_pdf()  # Core's malware scanner finds the attached test file
    scenario.new_hire()
    degree = next(d for d in docs if d["kind"] == "degree")
    started = (
        await client.post(
            "/v1/portal/documents",
            json={
                "document_id": degree["id"],
                "filename": "d.pdf",
                "content_type": "application/pdf",
                "size": len(infected),
            },
        )
    ).json()
    await client.put(
        f"/v1/portal/uploads/{started['upload_id']}/chunks/0",
        content=infected,
        headers={"content-type": "application/octet-stream"},
    )
    refused = await client.post(f"/v1/portal/uploads/{started['upload_id']}/complete")
    assert refused.status_code == 422
    assert refused.json()["code"] == "file_infected"
