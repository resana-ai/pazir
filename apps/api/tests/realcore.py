"""A real Resana Core for the tests (no stand-ins): the vendored ``platform/core`` as a container
next to the tests' PostgreSQL, with Mailpit receiving its mail and SMS, Redpanda carrying its
events and ClamAV scanning its files, and a MinIO for Pazira's own encrypted documents.

People are created the way they are in production: sign-up on Core's web pages with the code
e-mailed to them, an organisation created through Pazira's console client (so Core installs
Pazira for it), invitations accepted from the e-mailed link, Pazira's roles given by the owner as
product roles, phones verified with the code Core texts, and access tokens from the OAuth
authorization-code flow with PKCE for the ``pazira`` (console) and ``pazira-portal`` (new hire)
clients. An agent is a client registered dynamically (RFC 7591) that the person consents to, like
an MCP client in an IDE; its tokens carry Core's ``act`` claim. Pazira's own service account is
``pazira-api`` from ``deploy/resana/product.yaml``. Resana staff publish the labour-law pack.
"""

import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
from testcontainers.core.container import DockerContainer
from testcontainers.core.network import Network

REPO = Path(__file__).resolve().parents[3]
CORE_SOURCE = REPO / "platform" / "core"
MIRROR = os.environ.get("MIRROR", "mirror.gcr.io")
MAILPIT_IMAGE = os.environ.get("TEST_MAILPIT_IMAGE", f"{MIRROR}/axllent/mailpit:v1.31")
REDPANDA_IMAGE = os.environ.get("TEST_REDPANDA_IMAGE", f"{MIRROR}/redpandadata/redpanda:v26.2.2")
MINIO_IMAGE = os.environ.get(
    "TEST_MINIO_IMAGE", f"{MIRROR}/pgsty/minio:RELEASE.2026-08-04T00-00-00Z"
)
# Core's malware scanner, as in production: clamd with the signatures the image ships with
CLAMAV_IMAGE = os.environ.get("TEST_CLAMAV_IMAGE", f"{MIRROR}/clamav/clamav:stable")
# Products whose manifests Core loads next to Pazira's (Core's own copies, vendored with it): the
# hiring products Pazira takes new hires from.
PEER_MANIFESTS = ("kadr", "fori", "niroo", "moaref")
# the redirect URIs of the clients in deploy/resana/product.yaml (their defaults)
CLIENTS = {
    "pazira": "http://localhost:3000/api/auth/callback",
    "pazira-portal": "http://localhost:3002/welcome/api/auth/callback",
}
STAFF_SCOPE = "openid profile core.admin"  # Resana operations' own scope
AGENT_REDIRECT = "http://127.0.0.1:8976/callback"  # loopback, as MCP clients register
PASSWORD = "a long passphrase for tests " + secrets.token_hex(4)
SMS_DOMAIN = "sms.localhost"  # each SMS is a mail to <E.164 digits>@SMS_DOMAIN
# what the mail server (and so the SMS gateway) delivers: the suite's people's addresses and the
# mobiles ``random_mobile`` hands out. Any other number is refused, as a carrier fails a number
# that is switched off (``unreachable_mobile``).
DELIVERABLE = r"(@example\.org|^98912[0-9]{7}@sms\.localhost)$"
S3_USER, S3_SECRET = "pazira-test", secrets.token_urlsafe(18)
S3_BUCKET = "pazira"
# Resana's own operations people sign up with these addresses (CORE_STAFF_EMAILS)
STAFF_EMAILS = {
    key: f"resana-{key.removeprefix('usr_')}.{secrets.token_hex(3)}@example.org"
    for key in ("usr_ops",)
}


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_kafka(redpanda: DockerContainer) -> None:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        code, _ = redpanda.exec(["rpk", "cluster", "health", "--exit-when-healthy"])
        if code == 0:
            return
        time.sleep(1)
    raise RuntimeError("Redpanda did not become healthy")


def _wait_for_clamd(clamav: DockerContainer) -> None:
    """clamd answers ``PONG`` once its signatures are loaded (about 20 seconds)."""
    address = (clamav.get_container_host_ip(), int(clamav.get_exposed_port(3310)))
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(address, timeout=2) as sock:
                sock.sendall(b"zPING\0")
                if sock.recv(16).startswith(b"PONG"):
                    return
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError("clamd did not start")


def core_image() -> str:
    """The image of the vendored Core, tagged by the hash ``VENDOR.json`` records for the copy in
    the working tree (a re-vendored Core builds anew before it is committed); built once."""
    docker = shutil.which("docker") or "docker"
    vendored = json.loads((CORE_SOURCE / "VENDOR.json").read_text())["sha256"]
    tag = os.environ.get("TEST_CORE_IMAGE") or f"pazira/core:test-{vendored[:12]}"
    present = subprocess.run(  # noqa: S603 - fixed arguments
        [docker, "image", "inspect", tag], capture_output=True, check=False
    )
    if present.returncode != 0:
        command = [
            docker,
            "buildx",
            "build",
            "--load",
            "-f",
            str(CORE_SOURCE / "Dockerfile"),
            "--build-arg",
            f"MIRROR={MIRROR}",
            "-t",
            tag,
        ]
        ca = os.environ.get("BUILD_CA_FILE")
        if ca:
            command += ["--secret", f"id=ca,src={ca}"]
        subprocess.run([*command, str(CORE_SOURCE)], check=True)  # noqa: S603 - fixed arguments
    return tag


def random_mobile() -> str:
    """An Iranian mobile number nobody else in this run has (E.164)."""
    return f"+98912{secrets.randbelow(10**7):07d}"


def unreachable_mobile() -> str:
    """A mobile number the SMS gateway cannot deliver to (``DELIVERABLE``)."""
    return f"+98935{secrets.randbelow(10**7):07d}"


# the standard antivirus test file (eicar.org): every scanner reports it, nothing runs it
EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


def _pdf(objects: list[bytes], *, pad: int = 0) -> bytes:
    """A PDF of ``objects`` (object 1 the catalog) with a correct cross-reference table; ``pad``
    bytes of comment after the header stand in for a scan's image data."""
    out = bytearray(b"%PDF-1.4\n")
    for _ in range(pad // 64):
        out += b"%" + b"0" * 62 + b"\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return bytes(out)


def text_pdf(*lines: str, pad: int = 0) -> bytes:
    """A one-page PDF whose text layer holds ``lines`` (ASCII): what a scanner app exports, so
    Core's parser reads the text the way it reads a real upload."""
    shown = " T* ".join(
        "(" + line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj"
        for line in lines
    )
    stream = f"BT /F1 12 Tf 14 TL 72 720 Td {shown} ET".encode("ascii")
    return _pdf(
        [
            b"<</Type/Catalog/Pages 2 0 R>>",
            b"<</Type/Pages/Count 1/Kids[3 0 R]>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 4 0 R>>>>"
            b"/Contents 5 0 R>>",
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
            b"<</Length %d>>stream\n" % len(stream) + stream + b"\nendstream",
        ],
        pad=pad,
    )


def pdf_attaching(name: str, data: bytes) -> bytes:
    """A PDF that carries ``data`` as an attached file, the way malware travels in a PDF."""
    return _pdf(
        [
            b"<</Type/Catalog/Pages 2 0 R/Names<</EmbeddedFiles<</Names[(%s) 4 0 R]>>>>>>"
            % name.encode(),
            b"<</Type/Pages/Count 0/Kids[]>>",
            b"<</Type/EmbeddedFile/Length %d>>stream\n" % len(data) + data + b"\nendstream",
            b"<</Type/Filespec/F(%s)/EF<</F 3 0 R>>>>" % name.encode(),
        ]
    )


@dataclass
class Person:
    key: str
    name: str
    email: str
    browser: httpx.Client
    sub: str = ""
    phone: str | None = None
    tokens: dict[tuple[str, str], tuple[str, float]] = field(default_factory=dict)


class Core:
    """A running Core: its URLs, its mailbox and the people signed up in it."""

    def __init__(self, url: str, mailpit: str, kafka: str, pazira_port: int) -> None:
        self.url = url
        # Pazira's API as Core reaches it: the manifest's api_url and mcp.url (PAZIRA_API_URL); a
        # test that needs Core to call Pazira serves the app on this port of the test machine
        self.pazira_port = pazira_port
        self.pazira_mcp_url = f"http://host.docker.internal:{pazira_port}/mcp"
        self.platform_url = f"{url}/platform/v1"
        self.mailpit = mailpit
        self.kafka = kafka  # the event bus Core publishes to, as the tests reach it
        self.sms_domain = SMS_DOMAIN
        self.people: dict[str, Person] = {}
        self.orgs: dict[str, str] = {}
        self._agent_client: str | None = None
        self.endpoint_tls: EndpointTls | None = None  # set once Core trusts its CA

    # -- mail and SMS --------------------------------------------------------------------------
    def mails(self, address: str, *, after: float = 0) -> list[str]:
        """The text of every message to ``address`` since ``after``, newest first, digits Latin."""
        texts = []
        with httpx.Client(base_url=self.mailpit, timeout=10) as mail:
            found = mail.get(
                "/api/v1/search", params={"query": f'to:"{address}"', "limit": 200}
            ).json()
            for message in found.get("messages", []):
                created = message.get("Created", "")
                # Mailpit runs on this machine's clock: what it took before ``after`` is older
                if created and _epoch(created) < after - 0.05:
                    continue
                text = mail.get(f"/api/v1/message/{message['ID']}").json()
                texts.append(
                    _latin(
                        f"{text.get('Subject', '')}\n{text.get('Text', '')}\n{text.get('HTML', '')}"
                    )
                )
        return texts

    def wait_mail(
        self, address: str, *, after: float = 0, accept: Callable[[str], bool], timeout: float = 30
    ) -> str:
        """The newest message to ``address`` since ``after`` that ``accept`` takes; waits for it."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for text in self.mails(address, after=after):
                if accept(text):
                    return text
            time.sleep(0.3)
        raise AssertionError(f"no mail to {address} that the test accepts")

    def mail_to(self, address: str, *, after: float, pattern: str) -> str:
        """The first match of ``pattern`` in the newest message to ``address`` since ``after``."""
        text = self.wait_mail(
            address, after=after, accept=lambda body: bool(re.search(pattern, body))
        )
        match = re.search(pattern, text)
        assert match
        return match.group(1)

    def sms_box(self, phone: str) -> str:
        return f"{_e164_digits(phone)}@{self.sms_domain}"

    def sms(self, phone: str, *, after: float = 0) -> list[str]:
        """Every SMS Core sent to ``phone`` since ``after``, newest first."""
        return self.mails(self.sms_box(phone), after=after)

    def wait_sms(self, phone: str, *, after: float, contains: str = "") -> str:
        """The newest SMS to ``phone`` since ``after`` (with ``contains``); waits for it."""
        return self.wait_mail(self.sms_box(phone), after=after, accept=lambda t: contains in t)

    def sms_code(self, phone: str, *, after: float) -> str:
        """The six-digit code in the newest SMS to ``phone`` since ``after``."""
        return self.mail_to(self.sms_box(phone), after=after, pattern=r"\b(\d{6})\b")

    # -- people --------------------------------------------------------------------------------
    def browser(self) -> httpx.Client:
        return httpx.Client(
            base_url=self.url,
            follow_redirects=False,
            timeout=30,
            headers={"Accept-Language": "en"},
        )

    def sign_up(self, key: str, name: str, *, staff: bool = False) -> Person:
        email = (
            STAFF_EMAILS[key]
            if staff
            else f"{key.replace('_', '-')}.{secrets.token_hex(3)}@example.org"
        )
        browser = self.browser()
        csrf = _csrf(browser.get("/signup"))
        started = time.time()
        page = browser.post(
            "/signup",
            data={
                "name": name,
                "email": email,
                "password": PASSWORD,
                "csrf": csrf,
                "accept": "yes",
            },
        )
        assert page.status_code == 200, page.text[:500]
        code = self.mail_to(email, after=started, pattern=r"\b(\d{6})\b")
        done = browser.post(
            "/signin/code/verify",
            data={"email": email, "code": code, "csrf": csrf, "purpose": "verify"},
        )
        assert done.status_code in (302, 303), done.text[:500]
        person = Person(key=key, name=name, email=email, browser=browser)
        me = httpx.get(
            f"{self.platform_url}/me",
            headers={"Authorization": f"Bearer {self.token(person, 'openid profile')}"},
            timeout=10,
        )
        assert me.status_code == 200, me.text
        person.sub = str(me.json().get("id") or me.json().get("sub"))
        self.people[key] = person
        return person

    def create_org(self, key: str, owner: Person, name: str) -> str:
        """Created with the owner's token of Pazira's console client: Core installs Pazira."""
        created = httpx.post(
            f"{self.platform_url}/orgs",
            json={"name": name},
            headers={"Authorization": f"Bearer {self.token(owner, 'openid profile')}"},
            timeout=10,
        )
        assert created.status_code == 201, created.text
        org_id = str(created.json()["id"])
        self.orgs[key] = org_id
        return org_id

    def installed(self, org_id: str, owner: Person) -> dict[str, str]:
        """The products installed for the org in Core, each with how it was installed."""
        answer = httpx.get(
            f"{self.platform_url}/orgs/{org_id}/products",
            headers=self._as(owner, org_id),
            timeout=10,
        )
        assert answer.status_code == 200, answer.text
        return {str(i["product"]): str(i["source"]) for i in answer.json()["items"]}

    def set_installed(
        self, org_id: str, owner: Person, *, installed: bool, product: str = "pazira"
    ) -> None:
        """An owner or admin installs a product (Pazira unless named) for the org, or uninstalls
        it."""
        answer = httpx.request(
            "PUT" if installed else "DELETE",
            f"{self.platform_url}/orgs/{org_id}/products/{product}",
            headers=self._as(owner, org_id),
            timeout=10,
        )
        assert answer.status_code in ((200, 201) if installed else (204,)), answer.text

    def add_member(self, org_id: str, owner: Person, person: Person, role: str) -> None:
        started = time.time()
        invited = httpx.post(
            f"{self.platform_url}/orgs/{org_id}/invitations",
            json={"email": person.email, "role": role, "name": person.name},
            headers=self._as(owner, org_id),
            timeout=10,
        )
        assert invited.status_code == 201, invited.text
        token = self.mail_to(person.email, after=started, pattern=r"/invitations/([A-Za-z0-9_\-]+)")
        csrf = _csrf(person.browser.get(f"/invitations/{token}"))
        accepted = person.browser.post(f"/invitations/{token}/accept", data={"csrf": csrf})
        assert accepted.status_code in (302, 303), accepted.text[:500]

    def remove_member(self, org_id: str, owner: Person, person: Person) -> None:
        removed = httpx.delete(
            f"{self.platform_url}/orgs/{org_id}/members/{person.sub}",
            headers=self._as(owner, org_id),
            timeout=10,
        )
        assert removed.status_code in (200, 204), removed.text

    def set_roles(self, org_id: str, owner: Person, person: Person, roles: list[str]) -> None:
        """The owner gives a member Pazira's own roles (manifest ``roles``) in Resana."""
        answer = httpx.put(
            f"{self.platform_url}/orgs/{org_id}/members/{person.sub}/product-roles",
            json={"product": "pazira", "roles": roles},
            headers=self._as(owner, org_id),
            timeout=10,
        )
        assert answer.status_code == 200, answer.text

    def notifications(self, person: Person, org_id: str) -> list[dict[str, Any]]:
        """The person's in-app notifications from Pazira about ``org_id``, as the Resana bell
        shows them (Core asks for the organisation in ``X-Resana-Org``)."""
        headers = {
            "Authorization": f"Bearer {self.token(person, 'openid profile')}",
            "X-Resana-Org": org_id,
        }
        answer = httpx.get(
            f"{self.platform_url}/notifications",
            params={"limit": 100, "product": "pazira"},
            headers=headers,
            timeout=10,
        )
        assert answer.status_code == 200, answer.text
        return list(answer.json()["items"])

    def verify_phone(self, person: Person, phone: str) -> None:
        """Add ``phone`` to the person's Resana account with the code Core texts to it."""
        started = time.time()
        auth = {"Authorization": f"Bearer {self.token(person, 'openid profile')}"}
        sent = httpx.post(
            f"{self.platform_url}/me/phone",
            json={"phone": phone},
            headers={**auth, "Idempotency-Key": secrets.token_hex(8)},
            timeout=10,
        )
        assert sent.status_code == 202, sent.text
        code = self.sms_code(phone, after=started)
        verified = httpx.post(
            f"{self.platform_url}/me/phone/verify",
            json={"code": code},
            headers={**auth, "Idempotency-Key": secrets.token_hex(8)},
            timeout=10,
        )
        assert verified.status_code == 200, verified.text
        person.phone = phone

    def request_dsr(self, person: Person, kind: str) -> str:
        """The person asks Resana for their data (``access``) or its deletion (``delete``)."""
        answer = httpx.post(
            f"{self.platform_url}/me/dsr",
            json={"kind": kind},
            headers={
                "Authorization": f"Bearer {self.token(person, 'openid profile')}",
                "Idempotency-Key": secrets.token_hex(8),
            },
            timeout=10,
        )
        assert answer.status_code == 202, answer.text
        return str(answer.json()["dsr_id"])

    def my_dsr(self, person: Person) -> list[dict[str, Any]]:
        answer = httpx.get(
            f"{self.platform_url}/me/dsr",
            headers={"Authorization": f"Bearer {self.token(person, 'openid profile')}"},
            timeout=10,
        )
        assert answer.status_code == 200, answer.text
        return list(answer.json()["items"])

    def close_org(self, owner: Person, org_id: str) -> None:
        """The owner closes the organisation (Core answers 404 for it from then on)."""
        closed = httpx.post(
            f"{self.platform_url}/orgs/{org_id}/close",
            headers={
                "Authorization": f"Bearer {self.token(owner, 'openid profile')}",
                "Idempotency-Key": secrets.token_hex(8),
            },
            timeout=10,
        )
        assert closed.status_code == 200, closed.text

    def set_plan(self, staff: Person, org_id: str, plan_id: str) -> None:
        """Move an organisation to ``plan_id`` the way Resana operations do, in Core's console."""
        csrf = _csrf(staff.browser.get("/admin/orgs"))
        changed = staff.browser.post(
            f"/admin/orgs/{org_id}/plan", data={"plan_id": plan_id, "csrf": csrf}
        )
        assert changed.status_code in (302, 303), changed.text[:500]

    def publish_pack(
        self, staff: Person, *, year: int, effective_from: date, values: dict[str, int]
    ) -> dict[str, Any]:
        """Resana operations publish a reviewed labour-law pack (Core reference data)."""
        published = httpx.post(
            f"{self.platform_url}/reference/labor-law/packs",
            json={
                "year": year,
                "effective_from": effective_from.isoformat(),
                "source_ref": f"test pack {year}, reviewed for the integration suite",
                "reviewed_by": staff.name,
                "values": values,
            },
            headers={"Authorization": f"Bearer {self.token(staff, STAFF_SCOPE)}"},
            timeout=10,
        )
        assert published.status_code == 201, published.text
        return dict(published.json())

    def _as(self, person: Person, org_id: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token(person, 'openid profile')}",
            "X-Resana-Org": org_id,
        }

    def token(
        self,
        person: Person,
        scope: str,
        *,
        client: str = "pazira",
        agent: bool = False,
        resource: str | None = None,
    ) -> str:
        """An access token for ``person`` from the authorization-code flow (PKCE), cached until
        two minutes before it expires; ``resource`` binds it to an MCP server (RFC 8707)."""
        name = "agent" if agent else client
        cache_key = (scope, name + (f"@{resource}" if resource else ""))
        cached = person.tokens.get(cache_key)
        if cached and cached[1] > time.time() + 120:
            return cached[0]
        client_id, redirect = (
            (self.agent_client(), AGENT_REDIRECT) if agent else (client, CLIENTS[client])
        )
        verifier = secrets.token_urlsafe(48)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect,
            "scope": scope,
            "state": secrets.token_urlsafe(8),
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            **({"resource": resource} if resource else {}),
        }
        answer = person.browser.get("/oauth/authorize", params=params)
        if answer.status_code == 200 and 'name="decision"' in answer.text:
            query = httpx.QueryParams(params)
            answer = person.browser.post(
                "/oauth/consent",
                data={"query": str(query), "decision": "allow", "csrf": _csrf(answer)},
            )
        assert answer.status_code in (302, 303), answer.text[:500]
        code = parse_qs(urlparse(answer.headers["location"]).query)["code"][0]
        issued = httpx.post(
            f"{self.url}/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect,
                "client_id": client_id,
                "code_verifier": verifier,
                **({"resource": resource} if resource else {}),
            },
            timeout=10,
        )
        assert issued.status_code == 200, issued.text
        body = issued.json()
        person.tokens[cache_key] = (body["access_token"], time.time() + int(body["expires_in"]))
        return str(body["access_token"])

    def agent_client(self) -> str:
        """An MCP client registered dynamically, as Claude or an IDE registers itself."""
        if self._agent_client is None:
            registered = httpx.post(
                f"{self.url}/oauth/register",
                json={
                    "client_name": "Onboarding assistant (tests)",
                    "redirect_uris": [AGENT_REDIRECT],
                    "token_endpoint_auth_method": "none",
                    "grant_types": ["authorization_code", "refresh_token"],
                },
                timeout=10,
            )
            assert registered.status_code == 201, registered.text
            self._agent_client = str(registered.json()["client_id"])
        return self._agent_client

    def service_token(self, client_id: str, scope: str, **extra: str) -> str:
        issued = httpx.post(
            f"{self.url}/oauth/token",
            data={"grant_type": "client_credentials", "scope": scope, **extra},
            auth=(client_id, f"{client_id}-dev-secret"),
            timeout=10,
        )
        assert issued.status_code == 200, issued.text
        return str(issued.json()["access_token"])

    def decide_approval(
        self, person: Person, org_id: str, approval_id: str, decision: str = "approve"
    ) -> dict[str, Any]:
        """The person answers an agent's approval request (Resana's inbox, here its API)."""
        decided = httpx.post(
            f"{self.platform_url}/approvals/{approval_id}/decision",
            json={"decision": decision},
            headers=self._as(person, org_id),
            timeout=10,
        )
        assert decided.status_code == 200, decided.text
        return dict(decided.json())

    def audit_page(self, owner: Person, org_id: str, product: str = "pazira") -> str:
        """The organisation's audit log as its owner reads it on Core's console."""
        page = owner.browser.get(f"/orgs/{org_id}/audit", params={"product": product})
        assert page.status_code == 200, page.text[:300]
        return page.text

    # -- another hiring product --------------------------------------------------------------------
    def fori_records_hire(
        self, org_id: str, owner: Person, ref: str, hire: dict[str, Any], *, consented: bool
    ) -> None:
        """What Fori does when an applicant accepts an offer: when the applicant agreed, the grant
        for Pazira to read the hire (purpose ``pazira.onboarding``, subject ``hire:fori:<ref>``),
        then the record itself (``PUT /hires/{ref}``), which Core announces as
        ``core.hire.recorded``."""
        self.set_installed(org_id, owner, installed=True, product="fori")
        headers = {
            "Authorization": f"Bearer {self.service_token('fori-api', 'platform')}",
            "X-Resana-Org": org_id,
        }
        record = dict(hire)
        if consented:
            agreed = httpx.post(
                f"{self.platform_url}/grants",
                json={
                    "subject": f"hire:fori:{ref}",
                    "contact": hire["mobile"],
                    "purpose": "pazira.onboarding",
                    "org_id": org_id,
                },
                headers={**headers, "Idempotency-Key": secrets.token_hex(8)},
                timeout=10,
            )
            assert agreed.status_code == 201, agreed.text
            record["consent_grant_id"] = agreed.json()["id"]
        recorded = httpx.put(
            f"{self.platform_url}/hires/{ref}", json=record, headers=headers, timeout=10
        )
        assert recorded.status_code == 200, recorded.text


def _csrf(page: httpx.Response) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', page.text)
    assert match, f"no csrf field in {page.request.url}: {page.status_code} {page.text[:300]}"
    return match.group(1)


def _e164_digits(phone: str) -> str:
    digits = re.sub(r"\D", "", _latin(phone))
    return f"98{digits[1:]}" if digits.startswith("0") else digits


def _latin(text: str) -> str:
    return text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))


def _epoch(stamp: str) -> float:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(UTC).timestamp()


@dataclass
class ObjectStorage:
    """Pazira's own S3 bucket (object lock on), as the API reaches it."""

    endpoint: str
    access_key: str = S3_USER
    secret_key: str = S3_SECRET
    bucket: str = S3_BUCKET


@contextmanager
def running_minio(network: Network) -> Iterator[ObjectStorage]:
    """MinIO with a KMS key (Pazira asks for SSE-S3 on every object) and a lock-enabled bucket."""
    import boto3
    from botocore.config import Config

    kms = base64.b64encode(secrets.token_bytes(32)).decode()
    minio = (
        DockerContainer(MINIO_IMAGE)
        .with_network(network)
        .with_network_aliases("minio")
        .with_exposed_ports(9000)
        .with_env("MINIO_ROOT_USER", S3_USER)
        .with_env("MINIO_ROOT_PASSWORD", S3_SECRET)
        .with_env("MINIO_SITE_REGION", "ir-thr-1")
        .with_env("MINIO_KMS_SECRET_KEY", f"pazira-test:{kms}")
        .with_command(["server", "/data"])
    )
    with minio:
        endpoint = f"http://{minio.get_container_host_ip()}:{minio.get_exposed_port(9000)}"
        deadline = time.monotonic() + 60
        while True:
            try:
                if httpx.get(f"{endpoint}/minio/health/ready", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError("MinIO did not start")
            time.sleep(0.5)
        s3 = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name="ir-thr-1",
            aws_access_key_id=S3_USER,
            aws_secret_access_key=S3_SECRET,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        s3.create_bucket(Bucket=S3_BUCKET, ObjectLockEnabledForBucket=True)
        yield ObjectStorage(endpoint)


@dataclass(frozen=True)
class EndpointTls:
    """The certificate of a customer's HTTPS endpoint the suite serves (an HRIS receiving
    webhooks), issued for ``host.docker.internal`` by the suite's own CA. Core trusts that CA
    next to the public roots and, when there is one, the TLS-inspecting proxy's CA: verification
    stays on everywhere."""

    cert: Path
    key: Path


def _endpoint_tls(folder: Path) -> tuple[EndpointTls, Path]:
    """(the endpoint's certificate and key, the CA bundle Core verifies TLS with)."""
    from datetime import timedelta

    import certifi
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    now = datetime.now(UTC)

    def issue(
        subject: str, key: ec.EllipticCurvePrivateKey, issuer: x509.Name, signer: Any, ca: bool
    ) -> x509.Certificate:
        # what strict verification (Python 3.13+, VERIFY_X509_STRICT) asks of a chain: key
        # identifiers on both certificates, a critical CA constraint
        builder = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)]))
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=2))
            .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()),
                critical=False,
            )
        )
        if ca:
            builder = builder.add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=True,
                    crl_sign=True,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
        else:
            builder = (
                builder.add_extension(
                    x509.SubjectAlternativeName([x509.DNSName(subject)]), critical=False
                )
                .add_extension(
                    x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),
                    critical=False,
                )
                .add_extension(
                    x509.KeyUsage(
                        digital_signature=True,
                        content_commitment=False,
                        key_encipherment=False,
                        data_encipherment=False,
                        key_agreement=False,
                        key_cert_sign=False,
                        crl_sign=False,
                        encipher_only=False,
                        decipher_only=False,
                    ),
                    critical=True,
                )
            )
        return builder.sign(signer, hashes.SHA256())

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Pazira test endpoints CA")])
    ca_cert = issue("Pazira test endpoints CA", ca_key, ca_name, ca_key, True)
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf = issue("host.docker.internal", leaf_key, ca_name, ca_key, False)
    pem = serialization.Encoding.PEM
    tls = EndpointTls(folder / "endpoint.pem", folder / "endpoint.key")
    tls.cert.write_bytes(leaf.public_bytes(pem))
    tls.key.write_bytes(
        leaf_key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    tls.key.chmod(0o600)
    bundle = folder / "ca-bundle.pem"
    proxy = os.environ.get("TEST_CA_FILE")  # a TLS-inspecting proxy between Core and the internet
    bundle.write_bytes(
        Path(certifi.where()).read_bytes()
        + b"\n"
        + (Path(proxy).read_bytes() + b"\n" if proxy else b"")
        + ca_cert.public_bytes(pem)
    )
    bundle.chmod(0o644)
    return tls, bundle


@contextmanager
def running_core(network: Network, database_url: str) -> Iterator[Core]:
    """Mailpit, Redpanda and Core on ``network``; ``database_url`` is Core's database as seen
    from there."""
    manifests = Path(tempfile.mkdtemp(prefix="pazira-manifests-"))
    shutil.copy(REPO / "deploy" / "resana" / "product.yaml", manifests / "pazira.yaml")
    for product in PEER_MANIFESTS:
        source = CORE_SOURCE / "deploy" / "products" / f"{product}.yaml"
        if source.exists():
            shutil.copy(source, manifests / f"{product}.yaml")
    manifests.chmod(0o755)
    for path in manifests.iterdir():
        path.chmod(0o644)
    trust = Path(tempfile.mkdtemp(prefix="pazira-tls-"))
    trust.chmod(0o755)
    endpoint_tls, bundle = _endpoint_tls(trust)
    port, kafka_port, pazira_port = _free_port(), _free_port(), _free_port()
    url = f"http://localhost:{port}"
    mailpit = (
        DockerContainer(MAILPIT_IMAGE)
        .with_network(network)
        .with_network_aliases("mailpit")
        .with_exposed_ports(8025)
        .with_env("MP_SMTP_ALLOWED_RECIPIENTS", DELIVERABLE)
    )
    redpanda = (
        DockerContainer(REDPANDA_IMAGE)
        .with_network(network)
        .with_network_aliases("redpanda")
        .with_bind_ports(kafka_port, kafka_port)
        .with_command(
            [
                "redpanda",
                "start",
                "--mode=dev-container",
                "--smp=1",
                "--overprovisioned",
                f"--kafka-addr=internal://0.0.0.0:9092,external://0.0.0.0:{kafka_port}",
                f"--advertise-kafka-addr=internal://redpanda:9092,external://localhost:{kafka_port}",
            ]
        )
    )
    clamav = (
        DockerContainer(CLAMAV_IMAGE)
        .with_network(network)
        .with_network_aliases("clamav")
        .with_exposed_ports(3310)
    )
    with mailpit, redpanda, clamav:
        _wait_for_kafka(redpanda)
        _wait_for_clamd(clamav)
        mail_url = f"http://{mailpit.get_container_host_ip()}:{mailpit.get_exposed_port(8025)}"
        core = (
            DockerContainer(core_image())
            .with_network(network)
            .with_network_aliases("core")
            .with_bind_ports(8080, port)
            .with_volume_mapping(str(manifests), "/manifests", "ro")
            .with_env("CORE_ENV", "test")
            .with_env("CORE_SECRET_KEY", secrets.token_urlsafe(48))
            .with_env("CORE_CONTACT_HASH_KEY", secrets.token_urlsafe(48))
            .with_env("CORE_DATABASE_URL", database_url)
            .with_env("CORE_ISSUER", url)
            .with_env("CORE_PUBLIC_URL", url)
            # links for Pazira's server: another name for the same port (`core:8080` in compose)
            .with_env("CORE_INTERNAL_URL", url.replace("localhost", "127.0.0.1"))
            .with_env("CORE_PRODUCT_MANIFESTS", "/manifests")
            .with_env("CORE_SMTP_HOST", "mailpit")
            .with_env("CORE_SMTP_PORT", "1025")
            .with_env("CORE_SMTP_STARTTLS", "false")
            .with_env("CORE_SMS_PROVIDER", "smtp")  # e-mail-to-SMS gateway: SMS land in Mailpit
            .with_env("CORE_SMS_SMTP_DOMAIN", SMS_DOMAIN)
            .with_env("CORE_WORKERS_EMBEDDED", "true")
            .with_env("CORE_KAFKA_BOOTSTRAP", "redpanda:9092")
            .with_env("CORE_STAFF_EMAILS", json.dumps(list(STAFF_EMAILS.values())))
            .with_env("CORE_WEBHOOK_ALLOW_PRIVATE", "true")  # receivers live on the test network
            .with_env("CORE_CLAMD_HOST", "clamav")
            .with_env("CORE_REQUIRE_MALWARE_SCAN", "true")
            # the suite runs at any hour: Core's quiet hours (22:00-08:00 Tehran) would hold back
            # the SMS and e-mail the tests read; Core's own suite covers them
            .with_env("CORE_QUIET_HOURS", "")
            # one suite signs people in and texts the same few phones far more often than a
            # person would: Core's per-address limits stay on, with room for the suite
            .with_env("CORE_RATELIMIT_LOGIN_PER_MINUTE", "200")
            .with_env("CORE_OTP_PER_DESTINATION", "500")
            # an account deletion is erased by Core's scheduler job at once, not after 72 hours
            .with_env("CORE_DSR_ERASE_AFTER_HOURS", "0")
            .with_env("CORE_SCHEDULER_ERASURE_SECONDS", "1")
            .with_env("CORE_LOG_JSON", "false")
            .with_env("PAZIRA_API_URL", f"http://host.docker.internal:{pazira_port}")
            .with_kwargs(
                entrypoint=["sh", "-c"], extra_hosts={"host.docker.internal": "host-gateway"}
            )
            .with_command(["resana-core migrate && exec resana-core serve --port 8080"])
        )
        # the live-model tests: Core asks OpenRouter's free models with the key from the
        # environment (never from a file)
        if os.environ.get("OPENROUTER_API_KEY"):
            core = core.with_env("OPENROUTER_API_KEY", os.environ["OPENROUTER_API_KEY"])
        # what Core trusts: the public roots, the proxy's CA when there is one, and the CA of
        # the customers' endpoints the suite serves
        core = core.with_volume_mapping(str(bundle), "/etc/ssl/test-ca.pem", "ro").with_env(
            "SSL_CERT_FILE", "/etc/ssl/test-ca.pem"
        )
        with core:
            deadline = time.monotonic() + 120
            while True:
                try:
                    ready = httpx.get(f"{url}/.well-known/openid-configuration", timeout=2)
                    if ready.status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if time.monotonic() > deadline:
                    logs = core.get_logs()
                    raise RuntimeError(
                        "Core did not start:\n" + b"".join(logs).decode(errors="replace")[-4000:]
                    )
                time.sleep(1)
            running = Core(url, mail_url, f"localhost:{kafka_port}", pazira_port)
            running.endpoint_tls = endpoint_tls
            try:
                yield running
            finally:
                for person in running.people.values():
                    person.browser.close()
    shutil.rmtree(manifests, ignore_errors=True)
    shutil.rmtree(trust, ignore_errors=True)


def dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1)
