"""HR's side of personal information, the Sheba number and documents (product doc §3
"اطلاعات شخصی، شبا و مدارک"): masked for HR, complete only for a named reader, audited."""

from collections.abc import Callable
from typing import Any

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

NATIONAL_ID = "0084575948"
SHEBA = "IR820540102680020817909002"


async def upload(scenario: Any, document_id: str, content: bytes) -> dict[str, Any]:
    """The portal's resumable upload, chunk by chunk, as the new hire."""
    scenario.new_hire()
    started = await scenario.ok(
        "POST",
        "/v1/portal/documents",
        201,
        json={
            "document_id": document_id,
            "filename": "file.pdf",
            "content_type": "application/pdf",
            "size": len(content),
        },
    )
    size = started["chunk_size"]
    for index in range(started["chunks_total"]):
        await scenario.ok(
            "PUT",
            f"/v1/portal/uploads/{started['upload_id']}/chunks/{index}",
            content=content[index * size : (index + 1) * size],
            headers={"content-type": "application/octet-stream"},
        )
    stored: dict[str, Any] = await scenario.ok(
        "POST", f"/v1/portal/uploads/{started['upload_id']}/complete"
    )
    return stored


async def test_personal_info_and_sheba_are_masked_for_hr(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    url = f"/v1/new-hires/{hire['id']}"
    await scenario.invite_and_claim(hire["id"])
    scenario.hr()
    assert (await scenario.ok("GET", f"{url}/personal-info"))["submitted"] is False
    assert (await scenario.ok("GET", f"{url}/bank-account"))["submitted"] is False
    early = await scenario.client.post(
        f"{url}/personal-info/request-correction", json={"fields": ["address"]}
    )
    assert early.status_code == 409

    await scenario.consent_and_profile()
    scenario.hr()
    masked = await scenario.ok("GET", f"{url}/personal-info")
    assert masked["submitted"]
    assert NATIONAL_ID not in str(masked["fields"])
    assert masked["purposes"]["national_id"]
    full = await scenario.client.get(f"{url}/personal-info", params={"full": "true"})
    assert full.status_code == 403
    bank = await scenario.ok("GET", f"{url}/bank-account")
    assert bank["sheba_masked"].endswith(SHEBA[-4:])
    assert SHEBA not in str(bank)
    as_user("usr_member")
    assert (await scenario.client.get(f"{url}/personal-info")).status_code == 404

    as_user("usr_reader")
    complete = await scenario.ok("GET", f"{url}/personal-info", params={"full": "true"})
    assert complete["fields"]["national_id"] == NATIONAL_ID
    vague = await scenario.client.get(f"{url}/bank-account", params={"reveal_reason": "چرا"})
    assert vague.status_code == 422
    assert vague.json()["code"] == "reason_required"
    revealed = await scenario.ok(
        "GET", f"{url}/bank-account", params={"reveal_reason": "ثبت در لیست حقوق مهر"}
    )
    assert revealed["sheba"] == SHEBA
    as_user("usr_reader", agent=True)
    by_agent = await scenario.client.get(
        f"{url}/bank-account", params={"reveal_reason": "ثبت در لیست حقوق مهر"}
    )
    assert by_agent.status_code == 403
    assert by_agent.json()["code"] == "requires_human"

    scenario.hr()
    unknown = await scenario.client.post(
        f"{url}/personal-info/request-correction", json={"fields": ["shoe_size"]}
    )
    assert unknown.status_code == 422
    await scenario.ok(
        "POST",
        f"{url}/personal-info/request-correction",
        202,
        json={"fields": ["postal_code", "address"], "message": "کد پستی با آدرس نمی‌خواند"},
    )
    assert scenario.notified("usr_niloofar", "correction_requested")
    again = await scenario.ok("GET", f"{url}/personal-info")
    assert again["corrections_requested"][0]["fields"] == ["address", "postal_code"]


async def test_documents_review_request_waive_and_replace(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    url = f"/v1/new-hires/{hire['id']}"
    await scenario.invite_and_claim(hire["id"])
    await scenario.consent_and_profile()
    by_kind = {d["kind"]: d for d in (await scenario.ok("GET", "/v1/portal/documents"))["items"]}
    # a phone photo of the card, little text in it: Core reads it by OCR, Pazira's rules find the
    # fields
    card = await upload(
        scenario,
        by_kind["national_id_card"]["id"],
        scenario.pdf(f"card {NATIONAL_ID} born 1378/05/12"),
    )
    assert card["extraction"]["fields"] == {"national_id": NATIONAL_ID, "birth_date": "1999-08-03"}
    assert card["mismatch_count"] == 0  # the same as the profile the new hire entered
    confirm = f"/v1/portal/documents/{card['id']}/confirm-extraction"
    wrong = await scenario.client.post(confirm, json={"fields": {"national_id": "1234567890"}})
    assert wrong.status_code == 422
    confirmed = await scenario.ok(
        "POST", confirm, json={"fields": {"national_id": NATIONAL_ID, "shoe_size": "42"}}
    )
    assert confirmed["extraction"]["confirmed_fields"] == {"national_id": NATIONAL_ID}
    empty = await scenario.client.post(
        f"/v1/portal/documents/{by_kind['photo']['id']}/confirm-extraction",
        json={"fields": {}},
    )
    assert empty.status_code == 409
    missing = await scenario.client.post(
        "/v1/portal/documents/doc_nope/confirm-extraction", json={"fields": {}}
    )
    assert missing.status_code == 404

    as_user("usr_reader")
    detail = await scenario.ok("GET", f"/v1/documents/{card['id']}")
    assert detail["status"] == "uploaded"
    unexplained = await scenario.client.post(
        f"/v1/documents/{card['id']}/review", json={"decision": "reject"}
    )
    assert unexplained.status_code == 422
    rejected = await scenario.ok(
        "POST",
        f"/v1/documents/{card['id']}/review",
        json={"decision": "reject", "reason": "پشت کارت خوانا نیست"},
    )
    assert rejected["status"] == "rejected"
    assert scenario.notified("usr_niloofar", "document_rejected")
    link = await scenario.ok(
        "POST", f"/v1/documents/{card['id']}/download", json={"reason": "بایگانی پرونده‌ی پرسنلی"}
    )
    assert link["url"]

    scenario.hr()
    again = await scenario.ok(
        "POST",
        f"{url}/documents/request",
        201,
        json={"kind": "national_id_card", "reason": "لطفاً تصویر واضح‌تری بفرستید"},
    )
    assert again["status"] == "requested"
    for body, code in (
        ({"kind": "national_id_card", "reason": "دوباره بفرستید"}, 409),
        ({"kind": "passport", "reason": "برای سفر کاری"}, 422),
        ({"kind": "other", "reason": "برای بیمه‌ی تکمیلی"}, 422),
        ({"kind": "other", "title_fa": "گواهی", "reason": "کوتا"}, 422),
    ):
        refused = await scenario.client.post(f"{url}/documents/request", json=body)
        assert refused.status_code == code, (body, refused.text)
    extra = await scenario.ok(
        "POST",
        f"{url}/documents/request",
        201,
        json={"kind": "other", "title_fa": "گواهی سلامت", "reason": "شرط بیمه‌ی تکمیلی"},
    )
    assert extra["kind"] == "other"
    assert scenario.notified("usr_niloofar", "document_requested")
    waived = await scenario.ok(
        "POST",
        f"/v1/documents/{by_kind['degree']['id']}/waive",
        json={"reason": "مدرک در پرونده‌ی همکاری قبلی هست"},
    )
    assert waived["status"] == "waived"
    twice = await scenario.client.post(
        f"/v1/documents/{by_kind['degree']['id']}/waive", json={"reason": "دوباره چشم‌پوشی"}
    )
    assert twice.status_code == 409

    photo = await upload(scenario, by_kind["photo"]["id"], scenario.pdf("photo of someone else"))
    as_user("usr_reader")
    purged = await scenario.ok(
        "DELETE", f"/v1/documents/{photo['id']}", params={"reason": "عکس شخص دیگری بود"}
    )
    assert purged["status"] == "purged"
    gone = await scenario.client.get(f"/v1/documents/{photo['id']}/view-url")
    assert gone.status_code == 409
    listing = (await scenario.ok("GET", f"{url}/documents"))["items"]
    photos = sorted(d["status"] for d in listing if d["kind"] == "photo")
    assert photos == ["purged", "requested"]

    # waiving what is left clears the documents gap of the readiness
    scenario.hr()
    for doc in listing:
        if doc["status"] == "requested":
            await scenario.ok(
                "POST", f"/v1/documents/{doc['id']}/waive", json={"reason": "در جلسه‌ی حضوری دیدیم"}
            )
    readiness = await scenario.ok("GET", f"{url}/readiness")
    assert readiness["documents"]["missing"] == 0
    assert "documents_missing" not in {g["code"] for g in readiness["gaps"]}
