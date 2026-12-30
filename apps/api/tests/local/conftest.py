"""The API over a real PostgreSQL with Row-Level Security, without a Core and without Docker.

Set ``PAZIRA_TEST_PG_ADMIN`` (a superuser URL, ``postgresql://…/postgres``) to use a server that is
already running; otherwise the session's PostgreSQL container is used. Who the caller is and what
Core would answer come from the test; everything the product sends to Core is recorded. The same
journeys against a real Core live in ``tests/integration``."""

import asyncio
import os
import secrets
from collections.abc import AsyncIterator, Iterator
from typing import Any, cast

import asyncpg
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from pazira_api.mcp.tools import CATALOG
from pazira_api.platform.models import Entitlements, OrgMember, PlatformUser, StoredFile
from pazira_api.security import Principal, current_principal
from pazira_api.settings import get_settings

ORG = "org_local"
ROLE = "pazira_local_app"
PEOPLE = {
    "owner": ("نگار احمدی", "owner"),
    "manager": ("کاوه موسوی", "member"),
    "colleague": ("مهسا رضایی", "member"),
}
SCOPES = frozenset(scope for _, scope in CATALOG.values()) | {
    f"pazira.{name}:write" for name in ("new_hires", "contracts", "tasks", "checkins", "settings")
}


async def run(url: str, *statements: str) -> None:
    connection = await asyncpg.connect(url)
    try:
        for statement in statements:
            await connection.execute(statement)
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def local_template(request: pytest.FixtureRequest) -> Iterator[tuple[str, str]]:
    admin = os.environ.get("PAZIRA_TEST_PG_ADMIN")
    if not admin:
        admin = request.getfixturevalue("postgres").get_connection_url().replace("+asyncpg", "")
    name = f"pazira_local_{secrets.token_hex(4)}"
    base = admin.rsplit("/", 1)[0]
    owner = f"{base}/{name}".replace("postgresql://", "postgresql+asyncpg://")

    asyncio.run(run(admin, f"CREATE DATABASE {name}"))
    from alembic import command

    from pazira_api.migrate import config

    command.upgrade(config(owner), "head")
    asyncio.run(
        run(
            f"{base}/{name}",
            f"DO $$ BEGIN CREATE ROLE {ROLE} LOGIN PASSWORD '{ROLE}' NOSUPERUSER NOBYPASSRLS; "
            "EXCEPTION WHEN duplicate_object THEN NULL; END $$",
            f"GRANT USAGE ON SCHEMA public TO {ROLE}",
            # Relay migration tests drop and recreate newer tables. Reapply the
            # same application privileges on the disposable database only.
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {ROLE}",
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {ROLE}",
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {ROLE}",
            f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {ROLE}",
        )
    )
    yield admin, name
    asyncio.run(run(admin, f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))


@pytest.fixture
def local_urls(local_template: tuple[str, str]) -> Iterator[tuple[str, str]]:
    """Give each test its own tasks, settings, migration state and transaction boundaries."""
    admin, template = local_template
    name = f"pazira_case_{secrets.token_hex(6)}"
    base = admin.rsplit("/", 1)[0]
    owner = f"{base}/{name}".replace("postgresql://", "postgresql+asyncpg://")
    host = owner.split("@", 1)[1]
    asyncio.run(run(admin, f"CREATE DATABASE {name} TEMPLATE {template}"))
    try:
        yield owner, f"postgresql+asyncpg://{ROLE}:{ROLE}@{host}"
    finally:
        asyncio.run(run(admin, f"DROP DATABASE {name} WITH (FORCE)"))


class RecordingCore:
    """Core as these tests need it: who works here, and a record of what was sent."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, name: str) -> Any:
        """Whatever a test does not care about is written down and answered with nothing."""
        if name.startswith("_"):
            raise AttributeError(name)

        async def record(*args: Any, **given: Any) -> None:
            self.sent.append((name, given or {"args": args}))

        return record

    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool:
        person = PEOPLE.get(subject.removeprefix("user:"))
        return person is not None and (relation == "member" or person[1] == "owner")

    async def org_members(self, org_id: str) -> list[OrgMember]:
        return [OrgMember(user_id=k, name=n, role=r) for k, (n, r) in PEOPLE.items()]

    async def get_user(self, user_id: str) -> PlatformUser:
        return PlatformUser(id=user_id, name=PEOPLE.get(user_id, ("کاربر", ""))[0])

    async def entitlements(self, org_id: str) -> Entitlements:
        return Entitlements(plan="pazira-local", limits={"signatories": -1, "webhooks": -1})

    async def policy_check(self, **asked: Any) -> str:
        self.sent.append(("policy_check", asked))
        return "allow"

    async def notify(self, notification: Any) -> str:
        self.sent.append(("notify", {"notification": notification}))
        return f"ntf_{len(self.sent)}"

    async def create_grant(self, **_: Any) -> str:
        return f"grt_{secrets.token_hex(4)}"

    async def upload_file(self, **_: Any) -> StoredFile:
        return StoredFile(file_id=f"fil_{secrets.token_hex(4)}", scan="clean")

    async def render_document(self, **_: Any) -> str:
        return f"fil_{secrets.token_hex(4)}"

    async def download_file(self, file_id: str) -> bytes:
        return b"%PDF-1.7 " + file_id.encode()

    async def active_products(self, org_id: str) -> list[str]:
        return ["pazira"]

    async def official_holidays(self, *, year: int) -> list[dict[str, Any]]:
        return []


@pytest.fixture
def core() -> RecordingCore:
    return RecordingCore()


@pytest.fixture
def now_as() -> dict[str, Principal]:
    return {}


@pytest.fixture
def act(now_as: dict[str, Principal]) -> Any:
    def switch(who: str = "owner", *, agent: str | None = None) -> None:
        now_as["now"] = Principal(sub=who, scopes=SCOPES, org_id=ORG, token="local", agent=agent)

    switch()
    return switch


@pytest.fixture
async def app(
    local_urls: tuple[str, str],
    core: RecordingCore,
    now_as: dict[str, Principal],
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[FastAPI]:
    monkeypatch.setenv("PAZIRA_DATABASE_URL", local_urls[1])
    get_settings.cache_clear()
    from pazira_api.main import create_app

    async def decoded(_: str) -> dict[str, Any]:
        return {}

    monkeypatch.setattr("pazira_api.mcp.decode_token", decoded)
    monkeypatch.setattr("pazira_api.mcp.principal_from_claims", lambda *_: now_as["now"])
    application = create_app(cast(Any, core))
    application.dependency_overrides[current_principal] = lambda: now_as["now"]
    async with application.router.lifespan_context(application):
        yield application
    get_settings.cache_clear()


@pytest.fixture
async def client(app: FastAPI, act: Any) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Accept-Language": "fa", "X-Resana-Org": ORG, "Authorization": "Bearer local"},
    ) as http:
        yield http
