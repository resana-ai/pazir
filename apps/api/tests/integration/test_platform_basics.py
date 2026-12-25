"""Platform basics against PostgreSQL 18 and the real Resana Core.

Health, /v1/me, auth errors, idempotency, text PostgreSQL cannot store, RLS, the outbox relay to
Kafka and Core's audit log, consumers and MCP with real agent tokens.
"""

import secrets
import uuid
from collections.abc import Callable
from typing import Any

import anyio
import pytest
from fastapi import APIRouter, FastAPI, Response
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel
from sqlalchemy import select, text

from pazira_api import mcp as mcp_module
from pazira_api.db import system_session, tenant_session
from pazira_api.events.consumer import handle
from pazira_api.events.handlers import HANDLERS
from pazira_api.events.outbox import audit, emit
from pazira_api.events.relay import relay_once
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import DsrRecord
from pazira_api.models.platform import OutboxEvent
from pazira_api.platform.http import HttpPlatform
from pazira_common.cloudevents import dumps, loads, make_event

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_health(client: AsyncClient) -> None:
    assert (await client.get("/livez")).json() == {"status": "ok"}
    assert (await client.get("/readyz")).json() == {"status": "ok"}
    metrics = await client.get("/metrics")
    assert "http_server_request_duration_seconds" in metrics.text


async def test_me_reports_orgs_and_relations(
    client: AsyncClient, as_user: Callable[..., Any], people: Any
) -> None:
    me = (await client.get("/v1/me")).json()
    assert me["name"] == "نگار احمدی"
    assert me["org_id"] == people.org("org_test")
    assert set(me["relations"]) == {"owner", "admin", "member"}
    as_user("usr_member")
    assert (await client.get("/v1/me")).json()["relations"] == ["member"]


async def test_unauthenticated_requests_get_a_problem(app: FastAPI) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as anon:
        response = await anon.get("/v1/me", headers={"Accept-Language": "en"})
    assert response.status_code == 401
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["title"] == "Authentication required"


class Note(BaseModel):
    text: str


async def test_idempotency_key_replays_and_rejects_reuse(app: FastAPI, client: AsyncClient) -> None:
    calls: list[str] = []
    router = APIRouter(route_class=IdempotentRoute)

    @router.post("/v1/_notes", status_code=201)
    async def create_note(note: Note, response: Response) -> dict[str, str]:
        calls.append(note.text)
        response.headers["ETag"] = '"1"'
        return {"id": f"note_{len(calls)}", "text": note.text}

    app.include_router(router)
    key = {"Idempotency-Key": str(uuid.uuid4())}
    first = await client.post("/v1/_notes", json={"text": "سلام"}, headers=key)
    again = await client.post("/v1/_notes", json={"text": "سلام"}, headers=key)
    assert first.status_code == again.status_code == 201
    assert again.json() == first.json()
    assert again.headers["etag"] == '"1"'
    assert again.headers["idempotent-replayed"] == "true"
    assert calls == ["سلام"]
    reused = await client.post("/v1/_notes", json={"text": "دیگر"}, headers=key)
    assert reused.status_code == 422
    assert reused.json()["code"] == "idempotency_key_reused"
    no_key = await client.post("/v1/_notes", json={"text": "بدون کلید"})
    assert no_key.status_code == 201
    assert len(calls) == 2


async def test_text_postgres_cannot_store_is_a_422_problem(scenario: Any) -> None:
    await scenario.setup_org()
    client: AsyncClient = scenario.client
    employer = await client.put("/v1/settings/employer", json={"legal_name": "شرکت\x00آریا"})
    assert employer.status_code == 422
    assert employer.headers["content-type"] == "application/problem+json"
    assert employer.json()["errors"] == [
        {
            "loc": ["body", "legal_name"],
            "msg": "Text cannot contain the null character (U+0000)",
            "type": "null_character",
        }
    ]
    reminders = await client.put(
        "/v1/settings/reminders",
        content=b'{"task_offsets": [0], "doc_reminder_days": [3], "channels": ["sms"], '
        b'"quiet_hours": {"\\ud800": 1}}',
        headers={"content-type": "application/json"},
    )
    assert reminders.status_code == 422
    assert reminders.json()["errors"][0]["type"] == "unpaired_surrogate"
    assert (await client.get("/v1/tasks", params={"status": "pending\x00"})).status_code == 422
    hire = await scenario.create_hire()
    offer = await client.post(f"/v1/new-hires/{hire['id']}/offers", json={"conditions": ["\x00"]})
    assert offer.status_code == 422
    assert (await client.get(f"/v1/new-hires/{hire['id']}%00")).status_code == 422
    saved = await scenario.ok("PUT", "/v1/settings/employer", json={"legal_name": "شرکت آریا"})
    assert saved["legal_name"] == "شرکت آریا"


async def test_row_level_security_isolates_tenants(
    app: FastAPI, database_urls: tuple[str, str]
) -> None:
    from sqlalchemy.ext.asyncio import create_async_engine

    owner = create_async_engine(database_urls[0])
    async with owner.begin() as conn:
        await conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS rls_probe "
                "(id text primary key, tenant_id text not null)"
            )
        )
        await conn.execute(text("ALTER TABLE rls_probe ENABLE ROW LEVEL SECURITY"))
        await conn.execute(text("ALTER TABLE rls_probe FORCE ROW LEVEL SECURITY"))
        await conn.execute(text("DROP POLICY IF EXISTS tenant_isolation ON rls_probe"))
        from pazira_api.migrations.rls import POLICY

        await conn.execute(
            text(
                f"CREATE POLICY tenant_isolation ON rls_probe "
                f"USING ({POLICY}) WITH CHECK ({POLICY})"
            )
        )
        await conn.execute(text("GRANT SELECT, INSERT ON rls_probe TO pazira_app"))
    await owner.dispose()

    sessionmaker = app.state.sessionmaker
    async with tenant_session(sessionmaker, "org_a") as session:
        await session.execute(text("INSERT INTO rls_probe VALUES ('a1', 'org_a')"))
    async with tenant_session(sessionmaker, "org_b") as session:
        await session.execute(text("INSERT INTO rls_probe VALUES ('b1', 'org_b')"))
        assert (await session.execute(text("SELECT id FROM rls_probe"))).scalars().all() == ["b1"]
    with pytest.raises(Exception, match="row-level security"):
        async with tenant_session(sessionmaker, "org_b") as session:
            await session.execute(text("INSERT INTO rls_probe VALUES ('x', 'org_a')"))
    async with sessionmaker() as session:
        assert (await session.execute(text("SELECT count(*) FROM rls_probe"))).scalar_one() == 0
    async with system_session(sessionmaker) as session:
        assert (await session.execute(text("SELECT count(*) FROM rls_probe"))).scalar_one() == 2


async def test_outbox_is_relayed_once(app: FastAPI, people: Any, platform: HttpPlatform) -> None:
    """Public events go to Kafka (Core's event bus) once; audit lines to the organisation's audit
    log in Core, where its owner reads them."""
    from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

    org = people.org("org_test")
    target = "tsk_" + secrets.token_hex(6)
    sessionmaker = app.state.sessionmaker
    async with tenant_session(sessionmaker, org) as session:
        event_id = emit(
            session,
            type="pazira.task.assigned",
            subject=target,
            data={
                "task_id": target,
                "new_hire_id": "nh_1",
                "tenant_id": org,
                "kind": "generic",
                "owner_role": "it",
            },
            tenant_id=org,
        )
        audit(
            session,
            tenant_id=org,
            actor=people.uid("usr_admin"),
            action="task.create",
            target=target,
        )
    producer = AIOKafkaProducer(
        bootstrap_servers=people.core.kafka, enable_idempotence=True, acks="all"
    )
    await producer.start()
    try:
        assert await relay_once(sessionmaker, producer, platform) >= 2
        assert await relay_once(sessionmaker, producer, platform) == 0
    finally:
        await producer.stop()
    async with system_session(sessionmaker) as session:
        row = await session.get(OutboxEvent, event_id)
        assert row is not None
        assert row.published_at is not None

    consumer = AIOKafkaConsumer(
        "pazira.task", bootstrap_servers=people.core.kafka, auto_offset_reset="earliest"
    )
    await consumer.start()
    try:
        found: list[tuple[bytes | None, dict[str, Any]]] = []
        with anyio.fail_after(30):
            while not found:
                batches = await consumer.getmany(timeout_ms=1000)
                found += [
                    (r.key, loads(r.value))
                    for records in batches.values()
                    for r in records
                    if r.value and loads(r.value)["id"] == event_id
                ]
    finally:
        await consumer.stop()
    assert len(found) == 1
    key, event = found[0]
    assert key == target.encode()
    assert event["tenantid"] == org

    log = people.core.audit_page(people.person("usr_admin"), org)
    assert "task.create" in log
    assert target in log


async def test_consumers_are_idempotent_and_answer_dsr(
    app: FastAPI, people: Any, scenario: Any
) -> None:
    """A Resana user asks for a copy of their data: Core announces it, Pazira exports what it
    holds on them and reports back once, however often the event arrives."""
    await scenario.setup_org()
    hire = await scenario.create_hire()
    await scenario.ok("POST", f"/v1/new-hires/{hire['id']}/invite", json={})
    person = people.person("usr_niloofar")
    dsr_id = people.core.request_dsr(person, "access")
    event = make_event(
        type="core.dsr.requested",
        source=people.core.url,
        subject=dsr_id,
        data={
            "dsr_id": dsr_id,
            "kind": "access",
            "subject": {"emails": [person.email], "phones": [person.phone], "user_id": person.sub},
            "products": ["pazira"],
        },
    )
    runtime = app.state.runtime
    assert await handle(runtime, HANDLERS, dumps(event))
    assert not await handle(runtime, HANDLERS, dumps(event))  # the same event id: done already
    unknown = make_event(type="core.unknown.thing", source="x", subject="y", data={})
    assert not await handle(runtime, HANDLERS, dumps(unknown))
    async with system_session(app.state.sessionmaker) as session:
        record = await session.get(DsrRecord, dsr_id)
        assert record is not None
        assert (record.kind, record.status) == ("export", "completed")
        assert record.summary["items"] == [{"new_hire_id": hire["id"], "status": "exported"}]
    # the hire was found by the mobile Core verified: it is not linked to the account yet
    mine = next(d for d in people.core.my_dsr(person) if d["id"] == dsr_id)
    assert "pazira" in str(mine)
    assert (await scenario.ok("GET", f"/v1/new-hires/{hire['id']}"))["status"] == "invited"


MCP_HEADERS = {
    "accept": "application/json, text/event-stream",
    "content-type": "application/json",
    "x-resana-org": "org_test",
}


async def _rpc(
    http: AsyncClient, method: str, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    response = await http.post(
        "/mcp/",
        headers=MCP_HEADERS,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_mcp_tools_authenticate_like_rest(
    client: AsyncClient, as_user: Callable[..., Any]
) -> None:
    """An agent the person connected (its token carries ``act``) calls tools with the scopes the
    person granted it, like the REST API."""
    as_user("usr_admin", scopes=frozenset({"pazira.new_hires:read"}), agent=True)
    await _rpc(
        client,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "t", "version": "1"},
        },
    )
    tools = (await _rpc(client, "tools/list"))["result"]["tools"]
    assert {
        "start_onboarding",
        "get_onboarding_status",
        "send_contract_for_signature",
        "complete_probation_review",
        "list_onboarding_tasks",
        "complete_onboarding_task",
    } <= {tool["name"] for tool in tools}
    call = {"name": "get_onboarding_status", "arguments": {}}
    result = (await _rpc(client, "tools/call", call))["result"]
    assert result["structuredContent"]["items"] == []

    # the person let this agent see tasks only
    as_user("usr_admin", scopes=frozenset({"pazira.tasks:read"}), agent=True)
    denied = (await _rpc(client, "tools/call", call))["result"]
    assert denied["isError"]
    assert "insufficient-scope" in denied["content"][0]["text"]
    as_user("usr_admin", scopes=frozenset(), agent=True)  # nothing of Pazira's: not for Pazira
    stranger = (await _rpc(client, "tools/call", call))["result"]
    assert stranger["isError"]
    assert "invalid-token" in stranger["content"][0]["text"]


async def test_mcp_gate_follows_the_authority_contract(platform: HttpPlatform, people: Any) -> None:
    """Core's policy decides for agents: an outward action waits for the person's approval, which
    lets exactly one such call through; a critical one is always a person's; nothing is allowed
    for someone without an active account."""
    from pazira_api.mcp import Authority, ToolDeps, arrived, gate
    from pazira_api.security import Principal

    org = people.org("org_test")
    admin = people.uid("usr_admin")
    deps = ToolDeps(sessionmaker=None, platform=platform)  # type: ignore[arg-type]
    person = Principal(sub=admin, scopes=frozenset(), org_id=org)
    agent = Principal(
        sub=admin, scopes=frozenset(), org_id=org, agent=f"agt_{people.core.agent_client()}"
    )
    action = "pazira.send_contract_for_signature"
    arrived.set({"contract_id": "ctr_" + secrets.token_hex(4)})
    assert await gate(deps, person, authority=Authority.OUTWARD, action=action) is None
    pending = await gate(deps, agent, authority=Authority.OUTWARD, action=action)
    assert pending is not None
    assert pending["status"] == "pending_approval"
    assert await gate(
        deps, person, authority=Authority.CRITICAL, action=action, draft_id="drf_1"
    ) == {"status": "requires_human", "draft_id": "drf_1"}

    people.core.decide_approval(people.person("usr_admin"), org, pending["approval_id"])
    approved = await gate(deps, agent, authority=Authority.OUTWARD, action=action)
    assert approved is None
    again = await gate(deps, agent, authority=Authority.OUTWARD, action=action)
    assert again is not None
    assert again["status"] == "pending_approval"  # the approval was for one call

    gone = Principal(
        sub="usr_" + secrets.token_hex(8), scopes=frozenset(), org_id=org, agent=agent.agent
    )
    with pytest.raises(mcp_module.ToolError):
        await gate(deps, gone, authority=Authority.OUTWARD, action=action)


async def test_system_session_sees_outbox(app: FastAPI, people: Any) -> None:
    org = people.org("org_test")
    async with tenant_session(app.state.sessionmaker, org) as session:
        audit(session, tenant_id=org, actor=people.uid("usr_admin"), action="probe", target="x")
    async with system_session(app.state.sessionmaker) as session:
        assert (await session.scalars(select(OutboxEvent.id).limit(1))).first() is not None
