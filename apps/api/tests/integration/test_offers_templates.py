"""Stand-alone offers (human sending, portal answer with evidence, expiry) and contract templates
(organisation copies, locked clauses, legal review, diff, preview, retirement, letters)."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient

from pazira_api.db import tenant_session
from pazira_api.runtime import tenant_ctx
from pazira_api.services import offers
from pazira_common.persian import to_latin_digits

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_offer_is_sent_by_a_person_and_accepted_in_the_portal(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    client: AsyncClient = scenario.client
    offer = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/offers",
        201,
        json={
            "summary": {"message": "خوشحالیم که به ما می‌پیوندید."},
            "compensation": {"monthly_wage": {"amount": 180_000_000, "currency": "IRR"}},
            "conditions": ["ارائه‌ی گواهی عدم سوءپیشینه"],
        },
    )
    assert offer["status"] == "draft"
    assert offer["summary"]["position_title"] == "حسابدار ارشد"
    second = await client.post(f"/v1/new-hires/{hire['id']}/offers", json={})
    assert second.status_code == 409  # one open offer per new hire
    etag = (await client.get(f"/v1/offers/{offer['id']}")).headers["etag"]
    patched = await client.patch(
        f"/v1/offers/{offer['id']}", json={"conditions": None}, headers={"If-Match": etag}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["conditions"] == []  # null clears them
    pdf = await client.put(
        f"/v1/offers/{offer['id']}/document",
        files={"file": ("offer.pdf", scenario.pdf("Offer of employment"), "application/pdf")},
    )
    assert pdf.status_code == 200, pdf.text
    assert pdf.json()["has_document"]
    as_user("usr_hr", agent=True)
    by_agent = await client.post(f"/v1/offers/{offer['id']}/send", json={})
    assert by_agent.status_code == 403
    assert by_agent.json()["code"] == "requires_human"
    scenario.hr()
    sent = await scenario.ok("POST", f"/v1/offers/{offer['id']}/send", json={"channels": ["sms"]})
    assert sent["offer"]["status"] == "sent"
    code = sent["portal_link"].rsplit("/", 1)[1]
    invites = scenario.texts(scenario.mobile, "پیشنهاد همکاری در نقش حسابدار ارشد")
    assert invites
    assert code in invites[0]  # the portal link comes with it
    # no amounts in an SMS
    texts = [to_latin_digits(t) for t in scenario.sms(scenario.mobile)]
    assert all("180000000" not in t.replace(",", "").replace("٬", "") for t in texts)

    scenario.new_hire()
    await scenario.ok("POST", "/v1/portal/claim", json={"code": code})
    view = await scenario.ok("GET", "/v1/portal/offer")  # visible before consent
    assert view["compensation"]["monthly_wage"]["amount"] == 180_000_000
    assert view["document_url"]
    accepted = await scenario.ok("POST", "/v1/portal/offer/accept")
    assert accepted["status"] == "accepted"
    events = await scenario.events("pazira.offer.accepted")
    assert events[0]["data"]["new_hire_id"] == hire["id"]
    assert "amount" not in str(events[0]["data"])

    scenario.hr()
    detail = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}")
    assert detail["status"] == "offer_accepted"
    evidence = await scenario.ok("GET", f"/v1/offers/{offer['id']}/evidence")
    assert evidence["evidence"]["action"] == "accept"
    tasks = (await client.get("/v1/tasks", params={"new_hire_id": hire["id"]})).json()["items"]
    portal_task = next(t for t in tasks if t["template_task_id"] == "portal_profile")
    assert portal_task["active"]
    assert portal_task["assignee_user_id"] == scenario.uid("usr_niloofar")
    withdrawn = await client.post(f"/v1/offers/{offer['id']}/withdraw", json={"reason": "اشتباه"})
    assert withdrawn.status_code == 409


async def test_declined_and_expired_offers(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    offer = await scenario.ok("POST", f"/v1/new-hires/{hire['id']}/offers", 201, json={})
    sent = await scenario.ok("POST", f"/v1/offers/{offer['id']}/send", json={})
    code = sent["portal_link"].rsplit("/", 1)[1]
    scenario.new_hire()
    await scenario.ok("POST", "/v1/portal/claim", json={"code": code})
    declined = await scenario.ok("POST", "/v1/portal/offer/decline", json={"reason": "مسیر دور"})
    assert declined["status"] == "declined"
    assert scenario.notified("usr_hr", "offer_declined")  # who registered the new hire

    other = await scenario.create_hire(mobile="09127778899", name_fa="کاوه مرادی")
    late = await scenario.ok("POST", f"/v1/new-hires/{other['id']}/offers", 201, json={})
    await scenario.ok("POST", f"/v1/offers/{late['id']}/send", json={})
    runtime = scenario.runtime(days_ahead=8)
    async with tenant_session(runtime.sessionmaker, scenario.org()) as session:
        ctx = await tenant_ctx(runtime, session, scenario.org())
        assert await offers.expire_due(ctx) == 1
    expired = await scenario.ok("GET", f"/v1/offers/{late['id']}")
    assert expired["status"] == "expired"
    withdraw = await scenario.client.post(
        f"/v1/offers/{late['id']}/withdraw", json={"reason": "دیگر لازم نیست"}
    )
    assert withdraw.status_code == 409


async def test_template_copy_review_and_approval(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    await scenario.setup_org()
    client: AsyncClient = scenario.client
    scenario.hr()
    base = (await scenario.ok("GET", "/v1/base-templates"))["items"]
    assert {t["kind"] for t in base} == {"temporary", "permanent", "part_time", "probation"}
    temporary = next(t for t in base if t["kind"] == "temporary")
    copy = await scenario.ok(
        "POST",
        "/v1/contract-templates",
        201,
        json={"base_template_id": temporary["id"], "name": "موقت فروش"},
    )
    version_id = copy["versions"][0]["id"]
    version = await scenario.ok("GET", f"/v1/template-versions/{version_id}")
    # nobody has read our texts as a lawyer, and nothing may say so
    for text in base:
        own = await scenario.ok("GET", f"/v1/template-versions/{text['versions'][0]['id']}")
        assert own["legal_review"] is None
        assert "هنوز وکیل کار بررسی نکرده" in own["guidance"]["summary_fa"]
    assert "هنوز وکیل کار بررسی نکرده" in version["guidance"]["summary_fa"]
    letters = (await scenario.ok("GET", "/v1/letter-templates"))["items"]
    assert all(one["legal_review"] is None for one in letters if one["base"])
    assert version["status"] == "draft"
    url = f"/v1/template-versions/{version_id}"
    etag = (await client.get(url)).headers["etag"]
    clauses = version["clauses"]
    tampered = [dict(c) for c in clauses]
    tampered[0]["body"] = tampered[0]["body"] + " (تغییر)"
    locked = await client.patch(url, json={"clauses": tampered}, headers={"If-Match": etag})
    assert locked.status_code == 422
    assert locked.json()["code"] == "locked_clause_changed"
    emptied = await client.patch(url, json={"clauses": None}, headers={"If-Match": etag})
    assert (emptied.status_code, emptied.json()["fields"]) == (422, ["clauses"])
    unknown = [*clauses, {"id": "bonus", "title": "پاداش", "body": "پاداش {{bonus_amount}}"}]
    rejected = await client.patch(url, json={"clauses": unknown}, headers={"If-Match": etag})
    assert rejected.json()["variables"] == ["bonus_amount"]
    added = [*clauses, {"id": "training", "title": "آموزش", "body": "کارفرما دوره‌ی آموزشی می‌دهد."}]
    edited = await client.patch(url, json={"clauses": added}, headers={"If-Match": etag})
    assert edited.status_code == 200, edited.text
    diff = await scenario.ok("GET", f"{url}/diff")
    assert [c["clause_id"] for c in diff["clauses"] if c["status"] == "added"] == ["training"]
    preview = await client.post(f"{url}/preview")
    assert preview.status_code == 200
    assert preview.content.startswith(b"%PDF")
    sent = await scenario.ok("POST", f"{url}/submit-review")
    as_user("usr_legal")
    await scenario.ok(
        "POST",
        f"{url}/comments",
        201,
        json={"body": "بند آموزش شفاف‌تر شود", "clause_id": "training"},
    )
    back = await scenario.ok(
        "POST",
        f"{url}/request-changes",
        json={"reason": "اصلاح بند"},
        headers={"If-Match": f'"{sent["version"]}"'},
    )
    assert back["status"] == "draft"
    comments = await scenario.ok("GET", f"{url}/comments")
    assert [c["kind"] for c in comments["items"]] == ["comment", "request_changes"]
    scenario.hr()
    sent = await scenario.ok("POST", f"{url}/submit-review")
    hr_approve = await client.post(f"{url}/approve", json={})
    assert hr_approve.status_code == 403
    as_user("usr_legal2")
    first = await scenario.ok(
        "POST", f"{url}/approve", json={}, headers={"If-Match": f'"{sent["version"]}"'}
    )
    assert first["status"] == "in_review"
    assert first["approvals_received"] == 1
    as_user("usr_legal")
    approved = await scenario.ok(
        "POST",
        f"{url}/approve",
        json={"notes": "تأیید شد"},
        headers={"If-Match": f'"{first["version"]}"'},
    )
    assert approved["status"] == "approved"
    assert approved["legal_review"]["reviewer_id"] == scenario.uid("usr_legal")
    frozen = await client.patch(url, json={"title": "x"}, headers={"If-Match": '"*"'})
    assert frozen.status_code in {409, 412}

    scenario.hr()
    hire = await scenario.create_hire()
    contract = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/contracts",
        201,
        json={"template_version_id": version_id, "variables": {"monthly_wage": 200_000_000}},
    )
    assert contract["contract"]["template_version_id"] == version_id
    nxt = await scenario.ok("POST", f"/v1/contract-templates/{copy['id']}/versions", 201)
    assert nxt["number"] == 2
    again = await client.post(f"/v1/contract-templates/{copy['id']}/versions")
    assert again.status_code == 409
    await scenario.ok("POST", f"{url}/retire")
    other = await scenario.create_hire(mobile="09127778899", name_fa="کاوه مرادی")
    retired = await client.post(
        f"/v1/new-hires/{other['id']}/contracts",
        json={"template_version_id": version_id, "variables": {"monthly_wage": 200_000_000}},
    )
    assert retired.status_code == 409
    assert retired.json()["code"] == "template_not_approved"
    rebase = await client.post(f"/v1/contract-templates/{copy['id']}/rebase")
    assert rebase.status_code == 409  # a draft is open


async def test_author_cannot_approve_and_letters_follow_review(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    await scenario.setup_org()
    as_user("usr_legal")
    base = (await scenario.ok("GET", "/v1/base-templates"))["items"]
    copy = await scenario.ok(
        "POST", "/v1/contract-templates", 201, json={"base_template_id": base[0]["id"]}
    )
    url = f"/v1/template-versions/{copy['versions'][0]['id']}"
    await scenario.ok("POST", f"{url}/submit-review")
    own = await scenario.client.post(f"{url}/approve", json={})
    assert own.status_code == 403
    assert own.json()["code"] == "self_approval"
    legal = await scenario.ok("GET", "/v1/legal-parameters")
    assert legal["current"]["values"]["min_monthly_wage"] == 150_000_000

    scenario.hr()
    letters = (await scenario.ok("GET", "/v1/letter-templates"))["items"]
    assert {letter["kind"] for letter in letters} >= {"welcome", "probation_confirmed"}
    mine = await scenario.ok(
        "POST",
        "/v1/letter-templates",
        201,
        json={
            "kind": "welcome",
            "title": "خوش آمدید",
            "body": "{{employee_name}} عزیز، خوش آمدید.",
        },
    )
    etag = (await scenario.client.get("/v1/letter-templates")).status_code
    assert etag == 200
    submitted = await scenario.ok(
        "PATCH",
        f"/v1/letter-templates/{mine['id']}",
        json={"status": "in_review"},
        headers={"If-Match": '"1"'},
    )
    assert submitted["status"] == "in_review"
    as_user("usr_legal")
    approved = await scenario.ok(
        "PATCH",
        f"/v1/letter-templates/{mine['id']}",
        json={"status": "approved"},
        headers={"If-Match": '"2"'},
    )
    assert approved["status"] == "approved"
