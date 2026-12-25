"""Large HR review queues preserve signer visibility, filters and stable paging."""

import secrets
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from pazira_api.db import tenant_session
from pazira_api.ids import new_id
from pazira_api.models import Contract, NewHire, Signatory, SignatureChallenge, SignatureRecord
from pazira_api.platform.models import OtpChallenge, PlatformUser
from pazira_api.security import Principal
from pazira_common.crypto import FieldCipher

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def seed(app: FastAPI, org: str) -> tuple[list[str], list[str], str]:
    now = datetime.now(UTC)
    marker = secrets.token_hex(6)
    signer = new_id("sgn")
    cipher = FieldCipher(app.state.settings.secret_bytes)
    drafts: list[str] = []
    contracts: list[str] = []
    async with tenant_session(app.state.sessionmaker, org) as db:
        db.add(
            Signatory(
                id=signer, tenant_id=org, user_id="owner", name="Reviewer", title="HR", sign_order=1
            )
        )
        for i in range(235):
            name = f"آرش میرزایی‌نژاد {i:03d}" if i < 228 else f"همکار {i}"
            hire = NewHire(
                id=new_id("nh"),
                tenant_id=org,
                name_fa=name,
                name_search="",
                mobile_cipher="x",
                mobile_key=f"{marker}{i}",
                mobile_masked="0912***0000",
                position_title="مهندس شیفت ۲",
                department=marker,
                start_date=now.date(),
                status="draft",
                needs_review=i != 227,
                source="kadr",
                created_at=now,
            )
            db.add(hire)
            if i < 227:
                drafts.append(hire.id)
            contract = Contract(
                id=new_id("ctr"),
                new_hire_id=hire.id,
                tenant_id=org,
                kind="temporary",
                template_version_id=new_id("tv"),
                created_by="owner",
                variables_cipher=cipher.encrypt(org, "{}"),
                body_cipher=cipher.encrypt(org, "private document"),
                sha256="a" * 64,
                signing_deadline=now.date() + timedelta(days=10),
                created_at=now,
                status="sent" if i != 226 else "employee_signed",
                employer_signatory_id=signer if i != 227 else new_id("sgn"),
            )
            db.add(contract)
            if i < 226:
                contracts.append(contract.id)
            if i == 226:
                db.add(
                    SignatureRecord(
                        id=new_id("sig"),
                        tenant_id=org,
                        contract_id=contract.id,
                        signer_role="employer",
                        signer_name="Reviewer",
                        method="otp",
                        document_sha256="a" * 64,
                        signed_at=now,
                        record_hash="b" * 64,
                    )
                )
    return sorted(drafts, reverse=True), sorted(contracts), marker


async def test_all_drafts_including_direct_review_link(
    app: FastAPI, client: AsyncClient, now_as: dict[str, Principal], act: Any
) -> None:
    org = "org_" + secrets.token_hex(6)
    now_as["now"] = replace(now_as["now"], org_id=org)
    drafts, _, marker = await seed(app, org)
    url = "/v1/drafts"
    params: dict[str, str | int] = {"q": f"ميرزايي نژاد شیفت 2 {marker}", "limit": 50}
    seen: list[str] = []
    for offset in range(0, 227, 50):
        response = await client.get(url, params={**params, "offset": offset})
        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 227
        seen.extend(h["id"] for h in data["items"])
    assert seen == drafts
    response = await client.post(
        "/mcp/",
        headers={"accept": "application/json, text/event-stream"},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "list_drafts",
                "arguments": {"q": params["q"], "source": "kadr", "limit": 10, "rows_from": 215},
            },
        },
    )
    result = response.json()["result"]["structuredContent"]
    assert result["count"] == 227
    assert "rows_from=225" in result["more"]
    assert [h["new_hire_id"] for h in result["items"]] == drafts[214:224]
    assert result["items"][0]["review_url"].endswith("/drafts?focus=" + drafts[214])
    assert "mobile" not in response.text
    direct = (await client.get(url, params={"focus": drafts[-1]})).json()
    assert [h["id"] for h in direct["items"]] == [drafts[-1]]
    assert (await client.get(url, params={"q": "0912"})).json()["count"] == 0
    assert (await client.get(url, params={"offset": -1})).status_code == 422
    act("manager")
    now_as["now"] = replace(now_as["now"], org_id=org)
    assert (await client.get(url)).status_code == 403


async def test_pending_signatures_page_and_employer_first(
    app: FastAPI, client: AsyncClient, now_as: dict[str, Principal], act: Any, core: Any
) -> None:
    org = "org_" + secrets.token_hex(6)
    now_as["now"] = replace(now_as["now"], org_id=org)
    _, contracts, marker = await seed(app, org)
    url = "/v1/signatures/pending"
    params: dict[str, str | int] = {"q": f"ميرزايي نژاد شیفت 2 {marker}", "limit": 50}
    seen: list[str] = []
    for offset in range(0, 226, 50):
        response = await client.get(url, params={**params, "offset": offset})
        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 226
        seen.extend(c["contract_id"] for c in data["items"])
    assert seen == contracts
    assert (await client.get(url, params={"q": "private document"})).json()["count"] == 0
    assert (await client.get(url, params={"limit": 0})).status_code == 422
    detail = await client.get("/v1/contracts/" + contracts[-1])
    assert detail.status_code == 200
    assert detail.json()["can_countersign"] is True
    record = "/v1/contracts/" + contracts[-1]
    challenge_url = record + "/countersign/challenge"
    challenge = {"viewed_to_end": True, "document_sha256": "a" * 64}
    owner = now_as["now"]
    now_as["now"] = replace(owner, scopes=owner.scopes - {"pazira.contracts:write"})
    assert (await client.get(record)).json()["can_countersign"] is False
    assert (await client.post(challenge_url, json=challenge)).status_code == 403
    now_as["now"] = owner
    use_private_otp(core)
    asked = await client.post(challenge_url, json=challenge)
    assert asked.status_code == 200
    assert asked.json()["destination_masked"]
    assert "09120000111" not in asked.text
    assert "+989120000111" not in asked.text
    # A code obtained in the employee role is invalid even if both roles belong
    # to one account. Reject it before consuming a verification attempt.
    challenge_id = asked.json()["challenge_id"]
    async with tenant_session(app.state.sessionmaker, org) as db:
        wrong = await db.get_one(SignatureChallenge, challenge_id)
        wrong.signer_role = "employee"
    wrong_role = await client.post(
        record + "/countersign",
        json={"challenge_id": challenge_id, "code": "000042", "document_sha256": "a" * 64},
    )
    assert wrong_role.status_code == 404
    async with tenant_session(app.state.sessionmaker, org) as db:
        restored = await db.get_one(SignatureChallenge, challenge_id)
        assert restored.attempts == 0
        restored.signer_role = "employer"
    answered = await client.post(
        record + "/countersign",
        json={
            "challenge_id": asked.json()["challenge_id"],
            "code": "000042",
            "document_sha256": "a" * 64,
        },
    )
    assert answered.status_code == 200
    assert answered.json()["next"] == "awaiting_employee_signature"
    assert (await client.get(record)).json()["can_countersign"] is False
    assert (await client.post(challenge_url, json=challenge)).status_code == 409
    assert (await client.get(url, params=params)).json()["count"] == 225
    act("owner", agent="assistant")
    now_as["now"] = replace(now_as["now"], org_id=org)
    assert (await client.get(url)).status_code == 403
    assert (await client.get("/v1/contracts/" + contracts[0])).json()["can_countersign"] is False


def use_private_otp(core: Any) -> None:
    """Record only in the fixture. The API still authorizes and binds each challenge."""
    outstanding = set()

    async def identity(user_id: str) -> PlatformUser:
        return PlatformUser(id=user_id, name="Reviewer", phone="+989120000111")

    async def issue(*, destination: str, purpose: str, binding: str) -> OtpChallenge:
        assert destination == "+989120000111"
        assert purpose == "pazira.contract"
        assert binding.startswith("contract:ctr_")
        assert binding.endswith(":owner")
        identifier = secrets.token_hex(8)
        outstanding.add(identifier)
        return OtpChallenge(
            id=identifier,
            expires_at=datetime.now(UTC) + timedelta(minutes=3),
            destination_masked="***0111",
        )

    async def verify(*, otp_id: str, code: str) -> str | None:
        if otp_id not in outstanding or code != "000042":
            return None
        outstanding.remove(otp_id)
        return "verified"

    core.get_user = identity
    core.send_otp = issue
    core.verify_otp = verify


async def test_assistant_hire_board_search_remains_scoped(
    app: FastAPI, client: AsyncClient, now_as: dict[str, Principal], act: Any
) -> None:
    org = "org_" + secrets.token_hex(6)
    now_as["now"] = replace(now_as["now"], org_id=org)
    drafts, _, marker = await seed(app, org)
    async with tenant_session(app.state.sessionmaker, org) as session:
        owned = await session.get_one(NewHire, drafts[0])
        owned.manager_user_id = "manager"

    async def call(**filters: Any) -> dict[str, Any]:
        response = await client.post(
            "/mcp/",
            headers={"accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "list_new_hires", "arguments": filters},
            },
        )
        assert response.status_code == 200
        result = response.json()["result"]
        assert not result.get("isError")
        assert "mobile" not in response.text
        return dict(result["structuredContent"])

    options = {
        "q": "ميرزايي نژاد شیفت 2",
        "status": ["draft"],
        "department": marker,
        "source": "kadr",
    }
    expected = await client.get("/v1/new-hires", params={**options, "limit": 100})
    assert expected.json()["total"] == 228
    pages = [await call(**options, rows_from=start, limit=100) for start in (1, 101, 201)]
    assert [p["total"] for p in pages] == [228] * 3
    assert "rows_from=101" in pages[0]["more"]
    assert "more" not in pages[2]
    assert len(pages[2]["items"]) == 28
    ids = [item["id"] for page in pages for item in page["items"]]
    assert ids == sorted(set(ids))
    assert len(ids) == 228
    assert (await call(**options, rows_from=240))["items"] == []
    assert (await call(q="0912"))["total"] == 0
    assert (await call(status=["invited"]))["total"] == 0
    act("manager")
    now_as["now"] = replace(now_as["now"], org_id=org)
    visible = await call(**options)
    assert visible["total"] == 1
    assert [item["id"] for item in visible["items"]] == [drafts[0]]
    act("owner")
    assert (await call(**options))["total"] == 0
