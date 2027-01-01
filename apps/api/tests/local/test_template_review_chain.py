"""Exercise contract-template reviews with PostgreSQL locks and the regular API and replay store."""

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from starlette.types import Message, Receive, Scope, Send

from pazira_api.catalog import BASE_TEMPLATES, LETTER_TEMPLATES
from pazira_api.security import Principal

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def reviewers(core: Any, monkeypatch: pytest.MonkeyPatch) -> set[str]:
    enabled = {"manager", "colleague", "owner"}
    original = core.authz_check

    async def granted(*, subject: str, relation: str, object: str) -> bool:
        if relation == "pazira_legal_reviewer":
            return subject.removeprefix("user:") in enabled and object == "org:org_local"
        return bool(await original(subject=subject, relation=relation, object=object))

    monkeypatch.setattr(core, "authz_check", granted)
    return enabled


@pytest.fixture
def login(act: Any, now_as: dict[str, Principal]) -> Any:
    def switch(who: str, *, agent: str | None = None) -> None:
        act(who, agent=agent)
        actor = now_as["now"]
        now_as["now"] = replace(
            actor, scopes=actor.scopes | {"pazira.templates:read", "pazira.templates:write"}
        )

    switch("owner")
    return switch


async def draft(client: AsyncClient) -> str:
    base = (await client.get("/v1/base-templates")).json()["items"][0]
    created = await client.post("/v1/contract-templates", json={"base_template_id": base["id"]})
    assert created.status_code == 201, created.text
    return f"/v1/template-versions/{created.json()['versions'][0]['id']}"


@pytest.mark.parametrize("keyed", [False, True])
async def test_next_draft_can_start_as_soon_as_approval_succeeds(
    client: AsyncClient, login: Any, reviewers: set[str], app: FastAPI, keyed: bool
) -> None:
    url = await draft(client)
    submitted = await client.post(f"{url}/submit-review")
    assert submitted.status_code == 200, submitted.text
    versions = f"/v1/contract-templates/{submitted.json()['template_id']}/versions"
    login("manager")
    first = await client.post(
        f"{url}/approve", json={}, headers={"If-Match": submitted.headers["etag"]}
    )
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "in_review"
    assert first.json()["approvals_received"] == 1
    login("owner")
    assert (await client.post(versions)).status_code == 409

    # Waiting for the full ASGI call would also wait for cleanup and hide the race.
    next_drafts: list[Response] = []

    async def observe(scope: Scope, receive: Receive, send: Send) -> None:
        async def publish(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] == 200:
                login("owner")
                next_drafts.append(await client.post(versions))
            await send(message)

        await app(scope, receive, publish)

    login("colleague")
    headers = {"If-Match": first.headers["etag"]}
    if keyed:
        headers["Idempotency-Key"] = "approve-" + first.json()["id"]
    async with AsyncClient(
        transport=ASGITransport(app=observe), base_url=client.base_url, headers=client.headers
    ) as reviewer:
        final = await reviewer.post(f"{url}/approve", json={}, headers=headers)
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "approved"
    assert final.json()["approved_by"] == "colleague"
    assert final.json()["approvals_received"] == 2
    [created] = next_drafts
    assert created.status_code == 201, created.text
    assert created.json()["number"] == 2
    assert created.json()["status"] == "draft"
    assert (await client.post(versions)).status_code == 409


async def test_stock_wording_matches_the_unreviewed_source(client: AsyncClient, login: Any) -> None:
    contracts = {entry["kind"]: entry for entry in BASE_TEMPLATES}
    letters = {entry["kind"]: entry for entry in LETTER_TEMPLATES}
    base_versions = (await client.get("/v1/base-templates")).json()["items"]
    assert len(base_versions) == len(contracts) == 4
    assert {row["kind"] for row in base_versions} == set(contracts)
    for template in base_versions:
        assert template["base"]
        [entry] = template["versions"]
        version = (await client.get(f"/v1/template-versions/{entry['id']}")).json()
        assert version["legal_review"] is None
        assert version["approved_by"] is None
        assert version["approvals_received"] == 0
        assert not version["can_approve"]
        for field in ("clauses", "guidance", "variables_schema", "rules", "limits"):
            assert version[field] == contracts[template["kind"]][field]
    rows = (await client.get("/v1/letter-templates")).json()["items"]
    public = [item for item in rows if item["base"]]
    assert len(public) == len(letters) == 5
    assert {row["kind"] for row in public} == set(letters)
    for letter in public:
        assert letter["legal_review"] is None
        assert letter["body"] == letters[letter["kind"]]["body"]
        assert letter["title"] == letters[letter["kind"]]["title_fa"]


async def test_a_deliberate_single_review_retains_its_original_rules(
    client: AsyncClient, login: Any, reviewers: set[str], app: FastAPI
) -> None:
    app.state.settings.template_approvals_required = 1
    url = await draft(client)
    login("manager")
    before = await client.get(url)
    changed = await client.patch(
        url, json={"title": "Revised draft"}, headers={"If-Match": before.headers["etag"]}
    )
    assert changed.status_code == 200
    login("owner")
    submitted = await client.post(f"{url}/submit-review")
    assert submitted.json()["approvals_required"] == 1
    login("manager")
    result = await client.post(f"{url}/approve", json={})
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "approved"
    assert result.json()["approvals_received"] == 1


async def test_two_distinct_humans_on_the_same_revision(
    client: AsyncClient, login: Any, reviewers: set[str], app: FastAPI
) -> None:
    settings = app.state.settings
    assert settings.template_approvals_required == 2
    url = await draft(client)
    submitted = await client.post(f"{url}/submit-review")
    assert submitted.status_code == 200, submitted.text
    current = submitted.headers["etag"]
    body = submitted.json()
    assert (body["approvals_required"], body["approvals_received"]) == (2, 0)
    assert not body["can_approve"]
    settings.template_approvals_required = 1
    approve = f"{url}/approve"
    headers = {"If-Match": current}
    assert (await client.post(approve, json={}, headers=headers)).status_code == 403
    login("manager", agent="agt_private")
    assert (await client.post(approve, json={}, headers=headers)).status_code == 403
    login("manager")
    assert (await client.post(approve, json={})).status_code == 428
    for invalid in ("*", '"1", ' + current, "W/" + current):
        refused = await client.post(approve, json={}, headers={"If-Match": invalid})
        assert refused.status_code == 412
    headers["Idempotency-Key"] = "review-" + body["id"]
    notes = {"notes": "private intermediate note"}
    one = await client.post(approve, json=notes, headers=headers)
    assert one.status_code == 200, one.text
    interim = one.json()
    assert interim["status"] == "in_review"
    assert interim["approvals_received"] == 1
    assert interim["legal_review"] is interim["approved_by"] is interim["approved_at"] is None
    assert interim["approved_by_me"]
    assert not interim["can_approve"]
    assert "private intermediate note" not in one.text
    assert "review_state" not in interim
    repeated = await client.post(approve, json=notes, headers=headers)
    assert repeated.status_code == 200
    assert repeated.json() == interim
    fresh = {"If-Match": one.headers["etag"]}
    duplicate = await client.post(approve, json={}, headers=fresh)
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "review_recorded"
    login("colleague")
    progress = await client.get(url)
    assert progress.headers["etag"] == fresh["If-Match"]
    assert progress.json()["approvals_received"] == 1
    assert not progress.json()["approved_by_me"]
    assert progress.json()["can_approve"]
    assert '"manager"' not in progress.text
    assert "private intermediate note" not in progress.text
    assert (await client.post(approve, json={}, headers={"If-Match": current})).status_code == 412
    approved = await client.post(approve, json={}, headers=fresh)
    assert approved.status_code == 200, approved.text
    result = approved.json()
    assert (result["approvals_received"], result["approvals_required"]) == (2, 2)
    assert (result["status"], result["approved_by"]) == ("approved", "colleague")
    assert (await client.post(approve, json={}, headers=fresh)).status_code == 409
    login("manager")
    assert (await client.get(url)).json()["approved_by_me"]


async def test_vote_is_locked_and_return_for_changes_cancels_it(
    client: AsyncClient, login: Any, reviewers: set[str], app: FastAPI
) -> None:
    app.state.settings.template_approvals_required = 2
    url = await draft(client)
    submitted = await client.post(f"{url}/submit-review")
    same = {"If-Match": submitted.headers["etag"]}
    login("manager")
    responses = await asyncio.gather(
        *(client.post(f"{url}/approve", json={}, headers=same) for _ in range(2))
    )
    assert sorted(r.status_code for r in responses) == [200, 412]
    held = await client.get(url)
    assert held.json()["approvals_received"] == 1
    headers = {"If-Match": held.headers["etag"]}
    reviewers.remove("manager")
    login("colleague")
    lost = await client.post(f"{url}/approve", json={}, headers=headers)
    assert lost.status_code == 409
    assert lost.json()["code"] == "review_reset_required"
    feedback = {"reason": "Please check the date"}
    stale = await client.post(f"{url}/request-changes", json=feedback, headers=same)
    assert stale.status_code == 412
    returned = await client.post(f"{url}/request-changes", json=feedback, headers=headers)
    assert returned.json()["status"] == "draft"
    assert returned.json()["approvals_received"] == 0
    login("owner")
    changed = await client.patch(
        url, json={"title": "Updated contract"}, headers={"If-Match": returned.headers["etag"]}
    )
    assert changed.status_code == 200
    next_review = await client.post(f"{url}/submit-review")
    assert next_review.json()["approvals_received"] == 0
    login("colleague")
    assert (await client.post(f"{url}/approve", json={}, headers=headers)).status_code == 412
    fresh = {"If-Match": next_review.headers["etag"]}
    new = await client.post(f"{url}/approve", json={}, headers=fresh)
    assert new.json()["status"] == "in_review"
    assert new.json()["approvals_received"] == 1
    reset = await client.post(
        f"{url}/request-changes", json=feedback, headers={"If-Match": new.headers["etag"]}
    )
    assert reset.json()["status"] == "draft"


async def test_a_legal_reviewer_who_edited_the_contract_cannot_sign_it_off(
    client: AsyncClient, login: Any, reviewers: set[str], app: FastAPI
) -> None:
    app.state.settings.template_approvals_required = 2
    url = await draft(client)
    login("manager")
    before = await client.get(url)
    edited = await client.patch(
        url, json={"title": "Revised conditions"}, headers={"If-Match": before.headers["etag"]}
    )
    assert edited.status_code == 200
    sent = await client.post(f"{url}/submit-review")
    assert sent.status_code == 200
    assert not sent.json()["can_approve"]
    denied = await client.post(
        f"{url}/approve", json={}, headers={"If-Match": sent.headers["etag"]}
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "self_approval"
    reset = await client.post(
        f"{url}/request-changes",
        json={"reason": "Ask an independent legal reviewer"},
        headers={"If-Match": sent.headers["etag"]},
    )
    assert reset.json()["status"] == "draft"


@pytest.mark.parametrize("through_return", [False, True])
async def test_edits_before_enabling_dual_review_cannot_be_self_approved(
    client: AsyncClient, login: Any, reviewers: set[str], app: FastAPI, through_return: bool
) -> None:
    settings = app.state.settings
    settings.template_approvals_required = 1
    url = await draft(client)
    login("manager")
    before = await client.get(url)
    edit = await client.patch(
        url, json={"title": "Corrected dates"}, headers={"If-Match": before.headers["etag"]}
    )
    assert edit.status_code == 200
    assert "editors" not in edit.json()
    if through_return:
        login("owner")
        submitted = await client.post(f"{url}/submit-review")
        assert submitted.status_code == 200
        assert submitted.json()["approvals_required"] == 1
        login("manager")
        assert (await client.get(url)).json()["can_approve"]
        login("colleague")
        returned = await client.post(f"{url}/request-changes", json={"reason": "Review dates"})
        assert returned.status_code == 200
        assert returned.json()["status"] == "draft"

    login("owner")
    settings.template_approvals_required = 2
    sent = await client.post(f"{url}/submit-review")
    assert sent.status_code == 200
    assert sent.json()["approvals_required"] == 2
    assert '"manager"' not in sent.text
    assert "editors" not in sent.json()
    settings.template_approvals_required = 1
    login("manager")
    assert not (await client.get(url)).json()["can_approve"]
    headers = {"If-Match": sent.headers["etag"]}
    denied = await client.post(f"{url}/approve", json={}, headers=headers)
    assert denied.status_code == 403
    assert denied.json()["code"] == "self_approval"
    login("colleague")
    first = await client.post(f"{url}/approve", json={}, headers=headers)
    assert first.status_code == 200
    assert first.json()["approvals_received"] == 1
    login("manager")
    denied = await client.post(
        f"{url}/approve", json={}, headers={"If-Match": first.headers["etag"]}
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "self_approval"
    assert (await client.get(url)).json()["status"] == "in_review"


async def test_non_author_submitter_cannot_review_their_submission(
    client: AsyncClient, login: Any, reviewers: set[str], app: FastAPI, core: Any
) -> None:
    url = await draft(client)
    login("manager")
    core.sent.clear()
    sent = await client.post(f"{url}/submit-review")
    assert sent.status_code == 200
    assert sent.json()["approvals_required"] == app.state.settings.template_approvals_required == 2
    assert not sent.json()["can_approve"]
    assert "submitted_by" not in sent.json()
    notices = [payload["notification"] for action, payload in core.sent if action == "notify"]
    assert notices
    assert all("manager" not in str(notice) and "owner" not in str(notice) for notice in notices)
    headers = {"If-Match": sent.headers["etag"]}
    deny = await client.post(f"{url}/approve", json={}, headers=headers)
    assert (deny.status_code, deny.json()["code"]) == (403, "self_approval")
    login("colleague")
    first = await client.post(f"{url}/approve", json={}, headers=headers)
    assert first.json()["approvals_received"] == 1
    assert "submitted_by" not in first.json()
    login("manager")
    assert not (await client.get(url)).json()["can_approve"]
    headers = {"If-Match": first.headers["etag"]}
    deny = await client.post(f"{url}/approve", json={}, headers=headers)
    assert deny.status_code == 403
    unchanged = await client.get(url)
    assert (unchanged.json()["status"], unchanged.json()["approvals_received"]) == ("in_review", 1)
