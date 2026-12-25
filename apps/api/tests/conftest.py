"""Shared fixtures: a real PostgreSQL 18, a real Resana Core with its Mailpit and Redpanda, and a
real MinIO (Testcontainers); migrations; a non-superuser app role (so Row-Level Security is
actually enforced); people signed up in Core; and HTTP clients that call the API with their real
access tokens."""

import asyncio
import json
import os
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import jsonschema
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

os.environ.setdefault("PAZIRA_DATABASE_URL", "postgresql+asyncpg://unused:unused@localhost:1/x")
os.environ.setdefault("PAZIRA_OIDC_ISSUER", "http://localhost:1")
os.environ.setdefault("PAZIRA_OIDC_JWKS_URL", "http://localhost:1/.well-known/jwks.json")
os.environ.setdefault("PAZIRA_SECRET_KEY", "test-secret-key-test-secret-key-0000")
os.environ.setdefault("PAZIRA_ENV", "test")

from pazira_api.security import Principal
from pazira_api.settings import get_settings
from pazira_common.jalali import to_gregorian, to_jalali

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts" / "events"
# PAZIRA_EVENT_SAMPLES=<dir> writes the first event of each type the tests read there, to refresh
# the real samples tests/unit/events/ holds
SAMPLES = os.environ.get("PAZIRA_EVENT_SAMPLES")


def matches_contract(event: dict[str, Any]) -> None:
    schema = json.loads((CONTRACTS / f"{event['type']}.json").read_text(encoding="utf-8"))
    jsonschema.validate(
        event, schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
    )
    if SAMPLES and not (sample := Path(SAMPLES) / f"{event['type']}.json").exists():
        sample.parent.mkdir(parents=True, exist_ok=True)
        sample.write_text(json.dumps(event, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _load_realcore() -> Any:
    """``--import-mode=importlib`` cannot import test modules by package; load the harness once."""
    import importlib.util
    import sys
    from pathlib import Path

    if "pazira_realcore" not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            "pazira_realcore", Path(__file__).with_name("realcore.py")
        )
        assert spec
        assert spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules["pazira_realcore"] = module
        spec.loader.exec_module(module)
    return sys.modules["pazira_realcore"]


realcore = _load_realcore()

POSTGRES_IMAGE = os.environ.get(
    "TEST_POSTGRES_IMAGE", f"{os.environ.get('MIRROR', 'mirror.gcr.io')}/library/postgres:18-alpine"
)
APP_ROLE, APP_PASSWORD = "pazira_app", "pazira_app"

RESOURCES = (
    "new_hires",
    "templates",
    "contracts",
    "documents",
    "tasks",
    "checkins",
    "probation",
    "settings",
)
ALL_SCOPES = frozenset(
    {f"pazira.{r}:{a}" for r in RESOURCES for a in ("read", "write")} | {"pazira.reports:read"}
)
PORTAL_SCOPES = frozenset({"pazira.portal:read", "pazira.portal:write"})


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


async def _create_app_role(owner_url: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(owner_url)
    async with engine.begin() as conn:
        await conn.execute(
            text(f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_PASSWORD}' NOSUPERUSER NOBYPASSRLS")
        )
        await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}"))
        await conn.execute(
            text(
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}"
            )
        )
        await conn.execute(
            text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}")
        )
    await engine.dispose()


@pytest.fixture(scope="session")
def network() -> Iterator[Any]:
    from testcontainers.core.network import Network

    with Network() as net:
        yield net


@pytest.fixture(scope="session")
def postgres(network: Any) -> Iterator[Any]:
    from testcontainers.community.postgres import PostgresContainer

    with (
        PostgresContainer(POSTGRES_IMAGE, driver="asyncpg")
        .with_network(network)
        .with_network_aliases("postgres") as pg
    ):
        yield pg


@pytest.fixture(scope="session")
def database_urls(postgres: Any) -> tuple[str, str]:
    """(owner url, app-role url). Owner runs migrations; the app role is subject to RLS."""
    from alembic import command

    from pazira_api.migrate import config

    owner_url = postgres.get_connection_url()
    command.upgrade(config(owner_url), "head")
    asyncio.run(_create_app_role(owner_url))
    user_part, host_part = owner_url.split("@", 1)
    scheme = user_part.split("://", 1)[0]
    return owner_url, f"{scheme}://{APP_ROLE}:{APP_PASSWORD}@{host_part}"


async def _create_core_database(owner_url: str) -> None:
    import asyncpg

    connection = await asyncpg.connect(owner_url.replace("+asyncpg", ""))
    try:
        await connection.execute("CREATE DATABASE core")
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def core(postgres: Any, network: Any) -> Iterator[Any]:
    """Resana Core from ``platform/core`` with its own database in the same PostgreSQL."""
    asyncio.run(_create_core_database(postgres.get_connection_url()))
    user, password = postgres.username, postgres.password
    with realcore.running_core(
        network, f"postgresql+asyncpg://{user}:{password}@postgres:5432/core"
    ) as running:
        yield running


@pytest.fixture(scope="session")
def storage(network: Any) -> Iterator[Any]:
    """Pazira's own bucket for contracts and documents: a real MinIO with object lock."""
    with realcore.running_minio(network) as running:
        yield running


# The test organisations and the people in them: key -> (name, organisation, Core role, Pazira's
# roles). They are created through Core's sign-up, organisation, invitation and product-role
# flows once per session; usr_niloofar is the new hire (a Resana account, no organisation).
PEOPLE: dict[str, tuple[str, str | None, str | None, list[str]]] = {
    "usr_admin": ("نگار احمدی", "org_test", "owner", []),
    "usr_hr": ("سارا محمدی", "org_test", "employee", ["pazira_people_ops"]),
    "usr_reader": ("مینا رحمانی", "org_test", "employee", ["pazira_sensitive_reader"]),
    "usr_legal": ("لیلا امینی", "org_test", "employee", ["pazira_legal_reviewer"]),
    "usr_legal2": ("نگین فرهمند", "org_test", "employee", ["pazira_legal_reviewer"]),
    "usr_ceo": ("مهدی صادقی", "org_test", "employee", ["pazira_signatory"]),
    "usr_manager": ("بهرام کریمی", "org_test", "employee", []),
    "usr_it": ("جواد رحیمی", "org_test", "employee", []),
    "usr_buddy": ("حامد نوری", "org_test", "employee", []),
    "usr_member": ("رضا کریمی", "org_test", "employee", []),
    "usr_other": ("سارا محمدی", "org_other", "owner", []),
    "usr_niloofar": ("نیلوفر رضایی", None, None, []),
}
ORG_NAMES = {"org_test": "شرکت آزمایشی", "org_other": "شرکت دیگر"}
# people who sign with a code Core texts them: their mobile is verified in Resana
WITH_PHONE = ("usr_niloofar", "usr_ceo")
# The plan the test organisations are on unless a test moves them (``plan`` fixture): no counts
# in the way of the scenarios, every feature on. Plans come from deploy/resana/product.yaml.
BASE_PLAN = "pazira-enterprise"
# The figures of the labour-law pack Resana operations publish for the suite's Jalali year (the
# real pack is published by Resana from the official decree; these are the suite's own).
PACK_VALUES = {
    "min_monthly_wage": 150_000_000,
    "housing_allowance": 12_000_000,
    "grocery_allowance": 30_000_000,
    "child_allowance_per_child": 15_000_000,
    "standard_weekly_hours": 44,
    "max_probation_months": 3,
    "insurance_employee_rate": 7,
    "insurance_employer_rate": 23,
}


@dataclass
class World:
    """Real ids of the session's organisations and people, by their test key."""

    core: Any
    orgs: dict[str, str]
    subs: dict[str, str]

    def uid(self, key: str) -> str:
        return self.subs[key]

    def org(self, key: str) -> str:
        return self.orgs.get(key, key)

    def person(self, key: str) -> Any:
        return self.core.people[key]

    def phone(self, key: str) -> str:
        phone = self.core.people[key].phone
        assert phone, f"{key} has no verified mobile"
        return str(phone)

    def set_plan(self, org: str, plan_id: str) -> None:
        self.core.set_plan(self.core.people["usr_ops"], self.org(org), plan_id)

    def publish_pack(self, **changes: int) -> None:
        """Resana operations publish this Jalali year's labour-law pack again, as a new revision:
        the suite's figures with ``changes``."""
        from pazira_api.domain.calendar import tehran_today

        year = to_jalali(tehran_today()).year
        self.core.publish_pack(
            self.core.people["usr_ops"],
            year=year,
            effective_from=to_gregorian(year, 1, 1),
            values={**PACK_VALUES, **changes},
        )

    def random_mobile(self) -> str:
        return str(realcore.random_mobile())

    def unreachable_mobile(self) -> str:
        """A number the SMS gateway cannot deliver to, like a phone that is switched off."""
        return str(realcore.unreachable_mobile())

    def newcomer(
        self,
        key: str,
        name: str,
        *,
        phone: bool = False,
        org: str | None = None,
        roles: tuple[str, ...] = (),
    ) -> str:
        """A person who signs up for one test (their account may be deleted or leave the
        organisation): a member of ``org`` with Pazira's ``roles`` when given. Returns their key
        (``key`` and a suffix)."""
        unique = f"{key}_{len(self.core.people)}"
        person = self.core.sign_up(unique, name)
        if phone:
            self.core.verify_phone(person, realcore.random_mobile())
        if org is not None:
            owner = self.core.people[next(k for k, v in PEOPLE.items() if v[1:3] == (org, "owner"))]
            self.core.add_member(self.org(org), owner, person, "employee")
            if roles:
                self.core.set_roles(self.org(org), owner, person, list(roles))
        self.subs[unique] = person.sub
        return unique


@pytest.fixture(scope="session")
def people(core: Any) -> World:
    owners = {
        org: key for key, (_, org, role, _) in PEOPLE.items() if role == "owner" and org is not None
    }
    core.sign_up("usr_ops", "عملیات رسانا", staff=True)  # Resana operations (Core staff)
    for org_key, owner_key in owners.items():
        owner = core.sign_up(owner_key, PEOPLE[owner_key][0])
        core.create_org(org_key, owner, ORG_NAMES[org_key])
    for key, (name, member_of, role, roles) in PEOPLE.items():
        if role == "owner":
            continue
        person = core.sign_up(key, name)
        if member_of is not None and role is not None:
            owner = core.people[owners[member_of]]
            core.add_member(core.orgs[member_of], owner, person, role)
            if roles:
                core.set_roles(core.orgs[member_of], owner, person, roles)
    for key in WITH_PHONE:
        core.verify_phone(core.people[key], realcore.random_mobile())
    world = World(core, dict(core.orgs), {k: p.sub for k, p in core.people.items()})
    for org in owners:
        world.set_plan(org, BASE_PLAN)
    for org, owner_key in owners.items():
        # created through Pazira's console client, so Core installed Pazira for it: Pazira's
        # service token may act there
        installed = core.installed(core.orgs[org], core.people[owner_key])
        assert installed.get("pazira") == "org_created", installed
    world.publish_pack()  # the labour-law pack in force, as Resana operations publish it
    return world


@pytest.fixture
def plan(people: World) -> Iterator[Callable[..., None]]:
    """``plan("pazira-free")`` moves the test organisation to that plan for this test."""
    moved: list[str] = []

    def move(plan_id: str, org: str = "org_test") -> None:
        people.set_plan(org, plan_id)
        moved.append(org)

    yield move
    for org in dict.fromkeys(moved):
        people.set_plan(org, BASE_PLAN)


SHARED_TABLES = (
    "contract_templates",
    "template_versions",
    "letter_templates",
    "checkin_templates",
    "holidays",
)


async def _clean(owner_url: str) -> None:
    """Every test starts from the migrated database: Resana's reference rows stay, the rest goes."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(owner_url)
    async with engine.begin() as conn:
        tables = [
            row[0]
            for row in await conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename <> 'alembic_version'"
                )
            )
        ]
        plain = [t for t in tables if t not in SHARED_TABLES]
        await conn.execute(text(f"TRUNCATE {', '.join(plain)}"))
        for table in SHARED_TABLES:
            # table names come from the constant above, never from input
            await conn.execute(text(f"DELETE FROM {table} WHERE tenant_id IS NOT NULL"))  # noqa: S608
    await engine.dispose()


def app_environment(database_url: str, core: Any, storage: Any) -> dict[str, str]:
    """The API wired to the real Core (its OIDC issuer and keys, its Platform API and the
    ``pazira-api`` service account from ``deploy/resana/product.yaml``) and the real MinIO."""
    return {
        "PAZIRA_DATABASE_URL": database_url,
        "PAZIRA_OIDC_ISSUER": core.url,
        "PAZIRA_OIDC_JWKS_URL": f"{core.url}/.well-known/jwks.json",
        "PAZIRA_PLATFORM_API_URL": core.platform_url,
        "PAZIRA_PLATFORM_TOKEN_URL": f"{core.url}/oauth/token",
        "PAZIRA_PLATFORM_CLIENT_ID": "pazira-api",
        "PAZIRA_PLATFORM_CLIENT_SECRET": "pazira-api-dev-secret",
        "PAZIRA_S3_ENDPOINT": storage.endpoint,
        "PAZIRA_S3_ACCESS_KEY": storage.access_key,
        "PAZIRA_S3_SECRET_KEY": storage.secret_key,
        "PAZIRA_S3_BUCKET": storage.bucket,
        "PAZIRA_MCP_ALLOWED_HOSTS": json.dumps(
            ["test", f"host.docker.internal:{core.pazira_port}"]
        ),
    }


@pytest.fixture
async def app(
    database_urls: tuple[str, str],
    core: Any,
    storage: Any,
    people: World,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[FastAPI]:
    await _clean(database_urls[0])
    for name, value in app_environment(database_urls[1], core, storage).items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    from pazira_api.main import create_app

    application = create_app()
    async with application.router.lifespan_context(application):
        yield application
    get_settings.cache_clear()


@pytest.fixture
async def platform(
    database_urls: tuple[str, str],
    core: Any,
    storage: Any,
    people: World,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[Any]:
    """Pazira's Core client as the API builds it: the ``pazira-api`` service account."""
    from pazira_api.platform.http import HttpPlatform

    for name, value in app_environment(database_urls[1], core, storage).items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    client = HttpPlatform(get_settings())
    yield client
    await client.aclose()
    get_settings.cache_clear()


type AsUser = Callable[..., Principal]


@dataclass
class Caller:
    """Who the test client is right now: the token and organisation it sends."""

    token: str = ""
    org: str | None = None


@pytest.fixture
def caller() -> Caller:
    return Caller()


@pytest.fixture
def as_user(people: World, caller: Caller) -> AsUser:
    """Switch the authenticated caller to a person signed up in Core:
    ``as_user("usr_member", scopes={...})``. The new hire's scopes (``PORTAL_SCOPES``) come from
    the portal's client; ``agent=True`` makes the call through a dynamically registered agent
    client the person consented to (the token carries ``act``)."""

    def switch(
        sub: str = "usr_admin",
        org: str | None = "org_test",
        scopes: frozenset[str] = ALL_SCOPES,
        agent: bool = False,
    ) -> Principal:
        person = people.person(sub)
        scope = " ".join(["openid", "profile", *sorted(scopes)])
        client = "pazira-portal" if scopes and scopes <= PORTAL_SCOPES else "pazira"
        token = people.core.token(person, scope, client=client, agent=agent)
        caller.token, caller.org = token, people.org(org) if org else None
        return Principal(
            sub=person.sub,
            scopes=frozenset(scopes),
            org_id=caller.org,
            token=token,
            name=person.name,
            agent=f"agt_{people.core.agent_client()}" if agent else None,
        )

    return switch


@pytest.fixture
async def client(
    app: FastAPI, as_user: AsUser, caller: Caller, people: World
) -> AsyncIterator[AsyncClient]:
    """The API in-process with the current caller's real token; ``X-Resana-Org: org_test`` (or
    another test organisation key) is sent as that organisation's real id."""

    async def authenticate(request: httpx.Request) -> None:
        if "authorization" not in request.headers and caller.token:
            request.headers["Authorization"] = f"Bearer {caller.token}"
        org = request.headers.get("x-resana-org")
        if org:
            request.headers["X-Resana-Org"] = people.org(org)
        elif caller.org:
            request.headers["X-Resana-Org"] = caller.org

    as_user()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Accept-Language": "fa"},
        event_hooks={"request": [authenticate]},
    ) as http:
        yield http


class _Receiving(BaseHTTPRequestHandler):
    received: list[tuple[dict[str, str], bytes]]

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        self.received.append(({k.lower(): v for k, v in self.headers.items()}, body))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_: Any) -> None:
        return


@dataclass
class Receiver:
    """A customer's HTTPS endpoint (an HRIS) on the test machine; Core reaches it as
    ``host.docker.internal`` and verifies its certificate. ``received`` holds each delivery's
    headers and body."""

    url: str
    received: list[tuple[dict[str, str], bytes]]


@pytest.fixture
def receiver(core: Any) -> Iterator[Receiver]:
    import ssl

    received: list[tuple[dict[str, str], bytes]] = []
    handler = type("Handler", (_Receiving,), {"received": received})
    server = ThreadingHTTPServer(("0.0.0.0", 0), handler)  # noqa: S104 - Core calls it from Docker
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(core.endpoint_tls.cert, core.endpoint_tls.key)
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    yield Receiver(f"https://host.docker.internal:{port}/hooks/pazira", received)
    server.shutdown()
    server.server_close()


# --- a ready-made organisation and new hire for the product's integration tests -------------------

NATIONAL_ID = "0084575948"
SHEBA = "IR820540102680020817909002"


class Scenario:
    """Steps of the product doc's main story, reused by the integration tests. People are the
    session's real Resana accounts (``uid("usr_manager")`` is the manager's real id); codes are
    the ones Core really texts, read from its SMS gateway."""

    def __init__(self, app: FastAPI, client: AsyncClient, as_user: AsUser, people: World) -> None:
        self.app, self.client, self.as_user, self.people = app, client, as_user, people
        self.core = people.core
        self.started = time.time()
        self.hire_key = "usr_niloofar"  # whose Resana account the new hire of the story is

    def uid(self, key: str) -> str:
        return self.people.uid(key)

    def org(self, key: str = "org_test") -> str:
        return self.people.org(key)

    def hr(self) -> None:
        self.as_user("usr_hr")

    def new_hire(self) -> None:
        self.as_user(self.hire_key, org=None, scopes=PORTAL_SCOPES)

    @property
    def mobile(self) -> str:
        """The new hire's mobile, verified in their Resana account."""
        return self.people.phone(self.hire_key)

    @staticmethod
    def start_date(days: int = 12) -> str:
        from datetime import timedelta

        from pazira_api.domain.calendar import WorkCalendar, tehran_today

        day = tehran_today() + timedelta(days=days)
        return WorkCalendar.of([]).next_working_day(day).isoformat()

    async def ok(self, method: str, url: str, expect: int = 200, **kwargs: Any) -> Any:
        response = await self.client.request(method, url, **kwargs)
        assert response.status_code == expect, (url, response.status_code, response.text)
        return (
            response.json()
            if response.content and "json" in response.headers.get("content-type", "")
            else response
        )

    # -- what reached people, as Core delivered it ----------------------------------------------
    # Core and its mailbox live for the whole session: only what was sent since this test began
    # counts.
    def notifications(self, key: str) -> list[dict[str, Any]]:
        """The person's in-app notifications from Pazira (Core's bell) since the test began,
        newest first."""
        from datetime import datetime

        return [
            n
            for n in self.core.notifications(self.people.person(key), self.org())
            if datetime.fromisoformat(n["created_at"]).timestamp() >= self.started - 0.05
        ]

    def notified(self, key: str, kind: str) -> list[dict[str, Any]]:
        """The person's notifications of one of Pazira's templates (``task_assigned``)."""
        return [n for n in self.notifications(key) if n.get("kind") == f"pazira.{kind}"]

    def kinds(self, *keys: str) -> set[str]:
        """The templates (without ``pazira.``) of what these people got since the test began."""
        return {
            str(n["kind"]).removeprefix("pazira.") for key in keys for n in self.notifications(key)
        }

    @staticmethod
    def pdf(*lines: str, pad: int = 0) -> bytes:
        """A PDF whose text layer holds ``lines``, as a phone's scanner app exports it (``pad``
        bytes more, as a scan's image adds)."""
        return bytes(realcore.text_pdf(*lines, pad=pad))

    @staticmethod
    def infected_pdf() -> bytes:
        """A PDF carrying the antivirus test file: Core's scanner reports it."""
        return bytes(realcore.pdf_attaching("eicar.com", realcore.EICAR))

    def sms(self, phone: str) -> list[str]:
        """The SMS Core sent to ``phone`` since the test began, newest first."""
        return list(self.core.sms(phone, after=self.started))

    def sms_code(self, phone: str, *, after: float) -> str:
        return str(self.core.sms_code(phone, after=after))

    def texts(self, phone: str, contains: str, *, at_least: int = 1) -> list[str]:
        """The SMS to ``phone`` since the test began that contain ``contains``; waits up to 30
        seconds for ``at_least`` of them (Core's worker sends them)."""
        deadline = time.monotonic() + 30
        while True:
            found = [t for t in self.sms(phone) if contains in t]
            if len(found) >= at_least or time.monotonic() > deadline:
                return found
            time.sleep(0.3)

    # -- the story ------------------------------------------------------------------------------
    async def setup_org(
        self, *, it: str = "usr_it", readers: tuple[str, ...] = ("usr_reader",)
    ) -> None:
        """The employer's details, the IT person (``it``), the CEO as signatory and the named
        readers of sensitive data."""
        self.as_user("usr_admin")
        await self.ok(
            "PUT",
            "/v1/settings/employer",
            json={
                "legal_name": "شرکت آزمایشی پخش",
                "national_company_id": "10101234567",
                "address": "تهران، خیابان آزادی",
                "workplaces": [
                    {"id": "wpl_hq", "name": "دفتر مرکزی", "address": "تهران، آزادی ۱۰"}
                ],
                "it_user_id": self.uid(it),
                "insurance_task_due_day": 15,
            },
        )
        await self.ok(
            "PUT",
            "/v1/settings/signatories",
            json={"items": [{"user_id": self.uid("usr_ceo"), "title": "مدیرعامل"}]},
        )
        await self.ok(
            "PUT",
            "/v1/settings/sensitive-readers",
            json={"user_ids": [self.uid(key) for key in readers]},
        )

    async def create_hire(self, **extra: Any) -> dict[str, Any]:
        self.hr()
        body = {
            "name_fa": self.people.person(self.hire_key).name,
            "mobile": self.mobile,
            "email": self.people.person(self.hire_key).email,
            "position_title": "حسابدار ارشد",
            "department": "مالی",
            "workplace_id": "wpl_hq",
            "start_date": self.start_date(),
            "employment_kind": "temporary",
            "manager_user_id": self.uid("usr_manager"),
            "buddy_user_id": self.uid("usr_buddy"),
            **extra,
        }
        hire: dict[str, Any] = await self.ok("POST", "/v1/new-hires", 201, json=body)
        return hire

    async def base_version(self, kind: str = "temporary") -> str:
        templates = (await self.ok("GET", "/v1/base-templates"))["items"]
        template = next(t for t in templates if t["kind"] == kind)
        return str(template["versions"][0]["id"])

    async def invite_and_claim(self, hire_id: str) -> None:
        self.hr()
        invite = await self.ok("POST", f"/v1/new-hires/{hire_id}/invite", json={})
        code = invite["portal_link"].rsplit("/", 1)[1]
        self.new_hire()
        await self.ok("POST", "/v1/portal/claim", json={"code": code})

    async def consent_and_profile(self) -> None:
        self.new_hire()
        await self.ok("POST", "/v1/portal/consent", json={"accepted": True, "version": "2026-10"})
        await self.ok(
            "PUT",
            "/v1/portal/profile",
            json={
                "name_on_card": "نیلوفر رضایی",
                "father_name": "علی",
                "national_id": NATIONAL_ID,
                "birth_date": "1999-08-03",
                "address": "اصفهان، خیابان چهارباغ",
                "postal_code": "1193653471",
            },
        )
        await self.ok("PUT", "/v1/portal/bank-account", json={"sheba": SHEBA})

    async def contract(self, hire_id: str, **variables: Any) -> str:
        self.hr()
        created = await self.ok(
            "POST",
            f"/v1/new-hires/{hire_id}/contracts",
            201,
            json={
                "template_version_id": await self.base_version(),
                "variables": {"monthly_wage": 180_000_000, **variables},
            },
        )
        return str(created["contract"]["id"])

    async def approved_and_sent(self, hire_id: str) -> tuple[str, str]:
        contract_id = await self.contract(hire_id)
        await self.ok("POST", f"/v1/contracts/{contract_id}/approve")
        sent = await self.ok("POST", f"/v1/contracts/{contract_id}/send", json={})
        return contract_id, str(sent["document_sha256"])

    async def employee_challenge(self, contract_id: str, sha: str) -> tuple[str, str]:
        """The new hire asks for a signing code: (challenge id, the code Core texted them)."""
        self.new_hire()
        asked = time.time()
        challenge = await self.ok(
            "POST",
            "/v1/portal/contract/challenge",
            json={"contract_id": contract_id, "document_sha256": sha, "viewed_to_end": True},
        )
        return str(challenge["challenge_id"]), self.sms_code(self.mobile, after=asked)

    async def employee_signs(self, contract_id: str, sha: str) -> Any:
        challenge_id, code = await self.employee_challenge(contract_id, sha)
        return await self.ok(
            "POST",
            "/v1/portal/contract/sign",
            json={
                "contract_id": contract_id,
                "challenge_id": challenge_id,
                "code": code,
                "document_sha256": sha,
            },
        )

    async def employer_challenge(self, contract_id: str, sha: str) -> tuple[str, str]:
        """The signatory asks for a countersigning code: (challenge id, the texted code)."""
        self.as_user("usr_ceo")
        asked = time.time()
        challenge = await self.ok(
            "POST",
            f"/v1/contracts/{contract_id}/countersign/challenge",
            json={"document_sha256": sha, "viewed_to_end": True},
        )
        return str(challenge["challenge_id"]), self.sms_code(
            self.people.phone("usr_ceo"), after=asked
        )

    async def employer_signs(self, contract_id: str, sha: str) -> Any:
        challenge_id, code = await self.employer_challenge(contract_id, sha)
        return await self.ok(
            "POST",
            f"/v1/contracts/{contract_id}/countersign",
            json={"challenge_id": challenge_id, "code": code, "document_sha256": sha},
        )

    async def signed_hire(self, **extra: Any) -> tuple[dict[str, Any], str]:
        """An onboarded-to-contract new hire: claimed, consenting, both signatures."""
        await self.setup_org()
        hire = await self.create_hire(**extra)
        await self.invite_and_claim(hire["id"])
        await self.consent_and_profile()
        contract_id, sha = await self.approved_and_sent(hire["id"])
        await self.employee_signs(contract_id, sha)
        await self.employer_signs(contract_id, sha)
        self.hr()
        return hire, contract_id

    async def events(self, event_type: str) -> list[dict[str, Any]]:
        """The events of ``event_type`` Pazira emitted, exactly as the relay puts them on Core's
        bus (Redpanda); each one must validate, as a whole CloudEvent, against the schema Pazira
        publishes in ``contracts/events``."""
        from sqlalchemy import select

        from pazira_api.db import system_session
        from pazira_api.models.platform import OutboxEvent
        from pazira_common.cloudevents import loads

        async with system_session(self.app.state.sessionmaker) as session:
            rows = (await session.scalars(select(OutboxEvent))).all()
        events = [e for e in (loads(r.payload) for r in rows) if e["type"] == event_type]
        for event in events:
            matches_contract(event)
        return events

    async def core_event(
        self, event_type: str, where: Callable[[dict[str, Any]], bool], nth: int = 1
    ) -> bytes:
        """The ``nth`` event Core published on its bus (``core.user.deleted`` on ``core.user``)
        whose data matches ``where``, published since the test began, as Pazira's consumer
        receives it; waits up to 30 seconds."""
        from aiokafka import AIOKafkaConsumer

        topic = ".".join(event_type.split(".")[:2])
        consumer = AIOKafkaConsumer(
            topic, bootstrap_servers=self.core.kafka, auto_offset_reset="earliest"
        )
        await consumer.start()
        deadline = time.monotonic() + 30
        try:
            while time.monotonic() < deadline:
                batch = await consumer.getmany(timeout_ms=500)
                for records in batch.values():
                    for record in records:
                        if record.timestamp < (self.started - 1) * 1000:
                            continue  # published before this test began
                        event = json.loads(record.value or b"{}")
                        if event.get("type") == event_type and where(event.get("data") or {}):
                            nth -= 1
                            if nth == 0:
                                return bytes(record.value or b"")
        finally:
            await consumer.stop()
        raise AssertionError(f"Core published no matching {event_type} in 30 s")

    async def audit_log(self, target: str, *actions: str) -> str:
        """The organisation's audit log as its owner reads it in Core, once it holds every one of
        ``actions`` on ``target``: Pazira's outbox is relayed first (the relay is the journeys
        worker's job, which the suite does not run), then Core's log is read for up to 30 s."""
        from aiokafka import AIOKafkaProducer

        from pazira_api.events.relay import relay_once

        producer = AIOKafkaProducer(
            bootstrap_servers=self.core.kafka, enable_idempotence=True, acks="all"
        )
        await producer.start()
        try:
            await relay_once(self.app.state.sessionmaker, producer, self.app.state.platform)
        finally:
            await producer.stop()
        deadline = time.monotonic() + 30
        while True:
            owner = self.people.person("usr_admin")
            log = str(self.core.audit_page(owner, self.org(), product="pazira"))
            if all(action in log for action in actions) and target in log:
                return log
            if time.monotonic() > deadline:
                raise AssertionError(f"Core's audit log lacks {actions} on {target}")
            await asyncio.sleep(0.5)

    def runtime(self, days_ahead: float = 0) -> Any:
        """The app's runtime with a clock moved forward (to fire timers and jobs)."""
        from dataclasses import replace
        from datetime import UTC, datetime, timedelta

        moment = datetime.now(UTC) + timedelta(days=days_ahead)
        return replace(self.app.state.runtime, clock=lambda: moment)


@pytest.fixture
def scenario(app: FastAPI, client: AsyncClient, as_user: AsUser, people: World) -> Scenario:
    return Scenario(app, client, as_user, people)
