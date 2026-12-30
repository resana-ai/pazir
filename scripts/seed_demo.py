"""Fictional Persian demo data for screenshots, GIFs and local runs (``make seed-demo``).

The story of the product doc (§1): «شرکت پخش تجهیزات پزشکی آریا» hires an accountant, a sales
expert and warehouse staff. Everything goes through the real services of the compose stack, as
people would do it:

* Resana Core: the demo people sign up on Core's pages (the codes come from Mailpit) and add their
  mobiles with the code Core texts them (each SMS is a mail in Mailpit); the owner creates the
  organisation with Pazira's console client, so Core installs Pazira, invites the others and
  gives them Pazira's roles; Resana operations (an address in ``CORE_STAFF_EMAILS``) move it to a
  plan in Core's console and publish the demo's labour-law pack;
* Pazira: HR, management, IT, two legal reviewers and the CEO use the authorization-code flow
  (PKCE) of the ``pazira`` client, the new hires with ``pazira-portal``'s, and the onboarding
  moves on through the API: a contract waiting for the new hire's signature, one waiting for the
  CEO's, an offer waiting for an answer, a withdrawal, someone in her second month with her
  check-in open and her probation coming due, warehouse staff imported from a CSV with contracts
  approved for one bulk send, and the organisation's own template with version 2 waiting for the
  reviewers.

Running it twice changes nothing: people sign in instead of signing up, and an organisation that
already has new hires is left alone. ``--env sara`` prints a token of a seeded person and the
organisation's id instead (``make token``), for curl and the contract fuzzer.
"""

import argparse
import base64
import hashlib
import re
import secrets
import time
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

from pazira_api.domain.calendar import WorkCalendar, tehran_today
from pazira_common.jalali import to_gregorian, to_jalali

CSRF = re.compile(r'name="csrf" value="([^"]+)"')
CODE = re.compile(r"\b(\d{6})\b")
INVITATION = re.compile(r"/invitations/([A-Za-z0-9_\-]+)")
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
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
STAFF_SCOPES = " ".join(
    ["openid", "profile"]
    + [f"pazira.{r}:{a}" for r in RESOURCES for a in ("read", "write")]
    + ["pazira.reports:read"]
)
PORTAL_SCOPES = "openid profile pazira.portal:read pazira.portal:write"
STAFF_SCOPE = "openid profile core.admin"  # Core's staff-only scope, granted only when named
ORG_NAME = "شرکت پخش تجهیزات پزشکی آریا"
PLAN = "pazira-subscription"
CONSENT_VERSION = "2026-10"
SHEBA = "IR820540102680020817909002"

# key → (name, Core role in the organisation or None for a new hire, Pazira's roles, mobile)
PEOPLE: dict[str, tuple[str, str | None, list[str], str | None]] = {
    "owner": ("نگار احمدی", "owner", [], None),
    "sara": ("سارا محمدی", "admin", ["pazira_people_ops", "pazira_sensitive_reader"], None),
    "karimi": ("بهرام کریمی", "employee", [], None),
    "hamed": ("حامد نوری", "employee", [], None),
    "javad": ("جواد رحیمی", "employee", [], None),
    "lawyer": ("لیلا امینی", "employee", ["pazira_legal_reviewer"], None),
    "counsel": ("مریم رضایی", "employee", ["pazira_legal_reviewer"], None),
    "ceo": ("مهدی صادقی", "employee", ["pazira_signatory"], "09121000001"),
    # new hires: a Resana account of their own and no organisation; they claim the invitation
    # in the portal with the mobile HR registered
    "niloofar": ("نیلوفر رضایی", None, [], "09131234567"),
    "ali": ("علی جعفری", None, [], "09121112233"),
    "samaneh": ("سمانه کاظمی", None, [], "09130000009"),
    "omid": ("امید توکلی", None, [], "09135550112"),
    "nazanin": ("نازنین فرهادی", None, [], "09135550111"),
}
PROFILES: dict[str, dict[str, str]] = {
    "niloofar": {
        "father_name": "علی",
        "national_id": "0084575948",
        "birth_date": "1999-08-03",
        "address": "اصفهان، خیابان چهارباغ، پلاک ۸",
        "postal_code": "1193653471",
    },
    "ali": {
        "father_name": "حسن",
        "national_id": "0499370899",
        "birth_date": "1996-02-11",
        "address": "تهران، نارمک، خیابان گلبرگ",
        "postal_code": "1648913511",
    },
    "samaneh": {
        "father_name": "محمود",
        "national_id": "0067749828",
        "birth_date": "1998-05-20",
        "address": "کرج، گوهردشت، بلوار موذن",
        "postal_code": "3175813651",
    },
    "omid": {
        "father_name": "رضا",
        "national_id": "0084572132",
        "birth_date": "1997-04-12",
        "address": "کرج، گوهردشت، خیابان چهارم",
        "postal_code": "3197916845",
    },
    "nazanin": {
        "father_name": "حسین",
        "national_id": "0499367121",
        "birth_date": "2000-01-25",
        "address": "کرج، مهرشهر، بلوار ارم",
        "postal_code": "3197916845",
    },
}
REMOTE_WORK = {
    "id": "remote_work",
    "locked": False,
    "title": "دورکاری",
    "body": "کارگر می‌تواند با هماهنگی مدیر مستقیم هفته‌ای یک روز دورکاری کند.",
}
# The demo's labour-law pack, published only when Resana has none in force (a fresh stack):
# fictional figures for local runs, not the official decree.
DEMO_PACK = {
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
class Config:
    core: str
    api: str
    mailpit: str
    web: str
    portal: str
    password: str
    domain: str
    ops_email: str


@dataclass
class Person:
    key: str
    name: str
    email: str
    browser: httpx.Client
    sub: str = ""
    tokens: dict[str, str] = field(default_factory=dict)


def csrf_of(page: httpx.Response) -> str:
    found = CSRF.search(page.text)
    if not found:
        raise SystemExit(f"no form on {page.url} ({page.status_code})")
    return found.group(1)


def ok(response: httpx.Response, *statuses: int) -> Any:
    """The JSON body of an answer with one of ``statuses`` (any 2xx when none is named)."""
    expected = response.status_code in statuses if statuses else response.is_success
    if not expected:
        raise SystemExit(
            f"{response.request.method} {response.request.url.path}: "
            f"{response.status_code} {response.text[:500]}"
        )
    return response.json() if response.content else None


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


def seen(cfg: Config, address: str) -> set[str]:
    with httpx.Client(base_url=cfg.mailpit, timeout=10) as mail:
        found = mail.get("/api/v1/search", params={"query": f'to:"{address}"', "limit": 100})
    return {m["ID"] for m in found.json().get("messages", [])}


def new_match(cfg: Config, address: str, before: set[str], pattern: re.Pattern[str]) -> str:
    """The first match of ``pattern`` in a message to ``address`` that was not there before
    (Persian digits read as Latin)."""
    deadline = time.time() + 60
    with httpx.Client(base_url=cfg.mailpit, timeout=10) as mail:
        while time.time() < deadline:
            found = mail.get("/api/v1/search", params={"query": f'to:"{address}"', "limit": 20})
            for item in found.json().get("messages", []):
                if item["ID"] in before:
                    continue
                text = mail.get(f"/api/v1/message/{item['ID']}").json()
                body = f"{text.get('Text', '')}\n{text.get('HTML', '')}".translate(DIGITS)
                match = pattern.search(body)
                if match:
                    return match.group(1)
            time.sleep(1)
    raise SystemExit(f"nothing reached {address}; is Mailpit at {cfg.mailpit}?")


def sms_box(mobile: str) -> str:
    """Core's e-mail-to-SMS gateway in the compose stack (``CORE_SMS_SMTP_DOMAIN``)."""
    return f"98{mobile.removeprefix('0')}@sms.localhost"


def sign_in(cfg: Config, key_: str, email: str, name: str) -> Person:
    """A browser signed in to Core as ``email``, signing the person up the first time."""
    browser = httpx.Client(
        base_url=cfg.core, timeout=30, follow_redirects=False, headers={"Accept-Language": "fa"}
    )
    csrf = csrf_of(browser.get("/signin"))
    before = seen(cfg, email)
    signed_in = browser.post(
        "/signin", data={"email": email, "password": cfg.password, "csrf": csrf, "next": ""}
    )
    if signed_in.status_code not in (302, 303):
        if not (signed_in.status_code == 200 and 'name="code"' in signed_in.text):
            # no account yet (an account whose address was never confirmed gets a new code)
            csrf = csrf_of(browser.get("/signup"))
            signed_up = browser.post(
                "/signup",
                data={
                    "name": name,
                    "email": email,
                    "password": cfg.password,
                    "csrf": csrf,
                    "accept": "yes",
                },
            )
            if signed_up.status_code != 200:
                raise SystemExit(f"could not sign up {email}: {signed_up.status_code}")
        code = new_match(cfg, email, before, CODE)
        verified = browser.post(
            "/signin/code/verify",
            data={"email": email, "code": code, "csrf": csrf, "purpose": "verify"},
        )
        if verified.status_code not in (302, 303):
            raise SystemExit(f"could not verify {email}: {verified.status_code}")
    person = Person(key_, name, email, browser)
    person.sub = str(me(cfg, person)["sub"])
    return person


def access_token(cfg: Config, person: Person, client: str, scope: str) -> str:
    """The authorization-code flow (PKCE S256) of one of Pazira's public clients."""
    cached = person.tokens.get(f"{client} {scope}")
    if cached:
        return cached
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    redirect = f"{cfg.portal if client == 'pazira-portal' else cfg.web}/api/auth/callback"
    params = {
        "response_type": "code",
        "client_id": client,
        "redirect_uri": redirect,
        "scope": scope,
        "state": secrets.token_urlsafe(8),
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    answer = person.browser.get("/oauth/authorize", params=params)
    if answer.status_code == 200 and 'name="decision"' in answer.text:
        answer = person.browser.post(
            "/oauth/consent",
            data={
                "query": str(httpx.QueryParams(params)),
                "decision": "allow",
                "csrf": csrf_of(answer),
            },
        )
    if answer.status_code not in (302, 303):
        raise SystemExit(f"sign-in of {person.email} was refused: {answer.status_code}")
    code = parse_qs(urlsplit(answer.headers["location"]).query)["code"][0]
    issued = httpx.post(
        f"{cfg.core}/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect,
            "client_id": client,
            "code_verifier": verifier,
        },
        timeout=10,
    )
    issued.raise_for_status()
    token = str(issued.json()["access_token"])
    person.tokens[f"{client} {scope}"] = token
    return token


def platform(cfg: Config, token: str, org_id: str | None = None) -> httpx.Client:
    headers = {"Authorization": f"Bearer {token}"}
    if org_id:
        headers["X-Resana-Org"] = org_id
    return httpx.Client(base_url=f"{cfg.core}/platform/v1", timeout=30, headers=headers)


def me(cfg: Config, person: Person) -> dict[str, Any]:
    with platform(cfg, access_token(cfg, person, "pazira", "openid profile")) as core:
        return dict(ok(core.get("/me")))


def add_mobile(cfg: Config, person: Person, mobile: str) -> None:
    """The person adds ``mobile`` to their Resana account with the code Core texts to it."""
    mine = me(cfg, person)
    if mine.get("phone_number") == f"+98{mobile.removeprefix('0')}" and mine.get(
        "phone_number_verified"
    ):
        return
    before = seen(cfg, sms_box(mobile))
    with platform(cfg, access_token(cfg, person, "pazira", "openid profile")) as core:
        ok(core.post("/me/phone", json={"phone": mobile}, headers=key()), 202)
        code = new_match(cfg, sms_box(mobile), before, CODE)
        ok(core.post("/me/phone/verify", json={"code": code}, headers=key()))


def organisation(cfg: Config, owner: Person) -> str:
    """Created with the console client's token, so Core installs Pazira for it."""
    for org in me(cfg, owner).get("orgs") or []:
        if org.get("name") == ORG_NAME:
            return str(org["id"])
    with platform(cfg, access_token(cfg, owner, "pazira", "openid profile")) as core:
        return str(ok(core.post("/orgs", json={"name": ORG_NAME}, headers=key()), 201)["id"])


def join(cfg: Config, owner: Person, org_id: str, member: Person, role: str) -> None:
    """The owner invites ``member`` (who accepts on Core's page) unless they already belong."""
    if any(o.get("id") == org_id for o in me(cfg, member).get("orgs") or []):
        return
    before = seen(cfg, member.email)
    with platform(cfg, access_token(cfg, owner, "pazira", "openid profile"), org_id) as core:
        ok(
            core.post(
                f"/orgs/{org_id}/invitations",
                json={"email": member.email, "role": role, "name": member.name},
                headers=key(),
            ),
            201,
        )
    token = new_match(cfg, member.email, before, INVITATION)
    page = member.browser.get(f"/invitations/{token}")
    member.browser.post(f"/invitations/{token}/accept", data={"csrf": csrf_of(page)})


def give_roles(cfg: Config, owner: Person, org_id: str, member: Person, roles: list[str]) -> None:
    with platform(cfg, access_token(cfg, owner, "pazira", "openid profile"), org_id) as core:
        ok(
            core.put(
                f"/orgs/{org_id}/members/{member.sub}/product-roles",
                json={"product": "pazira", "roles": roles},
            )
        )


def set_plan(ops: Person, org_id: str) -> None:
    page = ops.browser.get("/admin/orgs")
    moved = ops.browser.post(
        f"/admin/orgs/{org_id}/plan", data={"plan_id": PLAN, "csrf": csrf_of(page)}
    )
    if moved.status_code not in (302, 303):
        raise SystemExit(f"could not move the organisation to {PLAN}: {moved.status_code}")


def publish_pack(cfg: Config, ops: Person) -> None:
    """Resana operations publish the demo's labour-law pack for this Jalali year. Only staff may
    publish and only products read packs (``core.reference:read``), so the seed publishes once,
    before the story, as it does the first time it runs."""
    year = to_jalali(tehran_today()).year
    with platform(cfg, access_token(cfg, ops, "pazira", STAFF_SCOPE)) as core:
        ok(
            core.post(
                "/reference/labor-law/packs",
                json={
                    "year": year,
                    "effective_from": to_gregorian(year, 1, 1).isoformat(),
                    "source_ref": "demo pack for local runs (fictional figures, not the decree)",
                    "reviewed_by": ops.name,
                    "values": DEMO_PACK,
                },
                headers=key(),
            ),
            201,
        )


def working_day(offset: int) -> str:
    return WorkCalendar.of([]).next_working_day(tehran_today() + timedelta(days=offset)).isoformat()


class Story:
    """The demo people acting through Pazira's API with their own tokens."""

    def __init__(self, cfg: Config, org_id: str, people: dict[str, Person]) -> None:
        self.cfg, self.org_id, self.people = cfg, org_id, people

    def uid(self, who: str) -> str:
        return self.people[who].sub

    def call(self, who: str, method: str, url: str, *statuses: int, **kwargs: Any) -> Any:
        """``who`` calls the API: staff with the console's token in the organisation, new hires
        with the portal's."""
        person = self.people[who]
        portal = PEOPLE[who][1] is None
        token = access_token(
            self.cfg,
            person,
            "pazira-portal" if portal else "pazira",
            PORTAL_SCOPES if portal else STAFF_SCOPES,
        )
        headers = {"Authorization": f"Bearer {token}", "Accept-Language": "fa"}
        if not portal:
            headers["X-Resana-Org"] = self.org_id
        headers.update(kwargs.pop("headers", {}))
        with httpx.Client(base_url=self.cfg.api, timeout=60) as api:
            for _ in range(90):
                answer = api.request(method, url, headers=headers, **kwargs)
                # Core renders a contract's PDF in the background: Pazira refuses to send or sign
                # it until the PDF is there, and nothing changed, so asking again is safe
                if answer.status_code != 409 or answer.json().get("code") != "pdf_not_ready":
                    break
                time.sleep(1)
            return ok(answer, *statuses)

    # --- the organisation ------------------------------------------------------------------------

    def configure(self) -> None:
        self.call(
            "owner",
            "PUT",
            "/v1/settings/employer",
            json={
                "legal_name": ORG_NAME,
                "national_company_id": "10103456789",
                "registration_no": "۴۵۶۷۸۹",
                "address": "تهران، خیابان ولیعصر، کوچه‌ی نهم، پلاک ۱۲",
                "workplaces": [
                    {"id": "wpl_hq", "name": "دفتر مرکزی", "address": "تهران، ولیعصر، پلاک ۱۲"},
                    {"id": "wpl_wh", "name": "انبار کرج", "address": "کرج، جاده‌ی ملارد، کیلومتر ۵"},
                ],
                "it_user_id": self.uid("javad"),
                "insurance_task_due_day": 15,
            },
        )
        self.call(
            "owner",
            "PUT",
            "/v1/settings/portal",
            json={
                "welcome_fa": "به خانواده‌ی آریا خوش آمدید! هر سؤالی داشتید با منابع انسانی "
                "(سارا محمدی، داخلی ۲۱۴) در تماس باشید.",
            },
        )
        self.call(
            "owner",
            "PUT",
            "/v1/settings/signatories",
            json={"items": [{"user_id": self.uid("ceo"), "title": "مدیرعامل"}]},
        )
        self.call(
            "owner", "PUT", "/v1/settings/sensitive-readers", json={"user_ids": [self.uid("sara")]}
        )

    # --- steps of a new hire's journey -----------------------------------------------------------

    def hire(self, **body: Any) -> str:
        return str(self.call("sara", "POST", "/v1/new-hires", 201, json=body)["id"])

    def invite_and_claim(self, hire_id: str, who: str) -> None:
        invite = self.call("sara", "POST", f"/v1/new-hires/{hire_id}/invite", json={})
        code = invite["portal_link"].rsplit("/", 1)[1]
        self.call(who, "POST", "/v1/portal/claim", json={"code": code})
        self.call(
            who, "POST", "/v1/portal/consent", json={"accepted": True, "version": CONSENT_VERSION}
        )

    def profile(self, who: str) -> None:
        body = {"name_on_card": PEOPLE[who][0], **PROFILES[who]}
        self.call(who, "PUT", "/v1/portal/profile", json=body)
        self.call(who, "PUT", "/v1/portal/bank-account", json={"sheba": SHEBA})

    def approved_contract(self, hire_id: str, wage: int) -> str:
        """A temporary contract on Resana's base template, approved by HR (not sent)."""
        templates = self.call("sara", "GET", "/v1/base-templates")["items"]
        version = next(t for t in templates if t["kind"] == "temporary")["versions"][0]["id"]
        created = self.call(
            "sara",
            "POST",
            f"/v1/new-hires/{hire_id}/contracts",
            201,
            json={"template_version_id": version, "variables": {"monthly_wage": wage}},
        )
        contract_id = str(created["contract"]["id"])
        self.call("sara", "POST", f"/v1/contracts/{contract_id}/approve")
        return contract_id

    def contract(self, hire_id: str, wage: int) -> tuple[str, str]:
        """A temporary contract on Resana's base template, approved and sent."""
        contract_id = self.approved_contract(hire_id, wage)
        sent = self.call("sara", "POST", f"/v1/contracts/{contract_id}/send", json={})
        return contract_id, str(sent["document_sha256"])

    def employee_signs(self, who: str, contract_id: str, sha: str) -> None:
        box = sms_box(str(PEOPLE[who][3]))
        before = seen(self.cfg, box)
        challenge = self.call(
            who,
            "POST",
            "/v1/portal/contract/challenge",
            json={"contract_id": contract_id, "document_sha256": sha, "viewed_to_end": True},
        )
        self.call(
            who,
            "POST",
            "/v1/portal/contract/sign",
            json={
                "contract_id": contract_id,
                "challenge_id": challenge["challenge_id"],
                "code": new_match(self.cfg, box, before, CODE),
                "document_sha256": sha,
            },
        )

    def employer_signs(self, contract_id: str, sha: str) -> None:
        box = sms_box(str(PEOPLE["ceo"][3]))
        before = seen(self.cfg, box)
        challenge = self.call(
            "ceo",
            "POST",
            f"/v1/contracts/{contract_id}/countersign/challenge",
            json={"document_sha256": sha, "viewed_to_end": True},
        )
        self.call(
            "ceo",
            "POST",
            f"/v1/contracts/{contract_id}/countersign",
            json={
                "challenge_id": challenge["challenge_id"],
                "code": new_match(self.cfg, box, before, CODE),
                "document_sha256": sha,
            },
        )

    def approve_seed_template(self, version_id: str) -> None:
        """Have each demo reviewer read and vote on the same submitted draft."""
        path = f"/v1/template-versions/{version_id}"
        expected_version = None
        for index, (who, note) in enumerate(
            (
                ("lawyer", "بند دورکاری و مدت محرمانگی بررسی شد."),
                ("counsel", "ساعت کار و تعهدهای دو طرف بازبینی شد."),
            )
        ):
            current = self.call(who, "GET", path)
            if (
                current["status"] != "in_review"
                or not current["can_approve"]
                or current["approvals_received"] != index
                or (expected_version is not None and current["version"] != expected_version)
            ):
                raise SystemExit("The demo template changed before legal review")
            vote = self.call(
                who,
                "POST",
                f"{path}/approve",
                headers={"If-Match": f'"{current["version"]}"'},
                json={"notes": note},
            )
            if vote["status"] == "approved":
                return
            expected_version = vote["version"]
        raise SystemExit("The demo template did not reach approval")

    def revise(self, version: dict[str, Any], clauses: list[dict[str, Any]]) -> None:
        """HR edits a draft template version and sends it for legal review."""
        self.call(
            "sara",
            "PATCH",
            f"/v1/template-versions/{version['id']}",
            json={"clauses": clauses},
            headers={"If-Match": f'"{version["version"]}"'},
        )
        self.call("sara", "POST", f"/v1/template-versions/{version['id']}/submit-review")

    # --- the story -------------------------------------------------------------------------------

    def tell(self) -> dict[str, str]:
        self.configure()
        hires: dict[str, str] = {}
        team = {
            "manager_user_id": self.uid("karimi"),
            "buddy_user_id": self.uid("hamed"),
            "employment_kind": "temporary",
        }

        # 1. the accountant of the story: profile done, contract waiting for her signature, her
        #    first-day agenda published by her manager
        hires["niloofar"] = self.hire(
            name_fa=PEOPLE["niloofar"][0],
            mobile=PEOPLE["niloofar"][3],
            email=self.people["niloofar"].email,
            position_title="حسابدار ارشد",
            department="مالی",
            workplace_id="wpl_hq",
            start_date=working_day(9),
            **team,
        )
        self.invite_and_claim(hires["niloofar"], "niloofar")
        self.profile("niloofar")
        self.contract(hires["niloofar"], 180_000_000)
        self.call(
            "karimi",
            "POST",
            f"/v1/new-hires/{hires['niloofar']}/agenda",
            json={"preset": "first_day"},
        )
        self.call(
            "karimi",
            "PUT",
            f"/v1/new-hires/{hires['niloofar']}/team",
            json={
                "items": [
                    {
                        "user_id": self.uid("javad"),
                        "role": "کارشناس IT",
                        "intro": "لپ‌تاپ و دسترسی‌ها",
                    },
                    {
                        "user_id": self.uid("hamed"),
                        "role": "حسابدار",
                        "intro": "همراه شما در هفته‌ی اول",
                    },
                ]
            },
        )
        self.call("karimi", "POST", f"/v1/new-hires/{hires['niloofar']}/agenda/publish")

        # 2. signed by the new hire, waiting for the CEO's countersignature; IT has a laptop ready
        hires["ali"] = self.hire(
            name_fa=PEOPLE["ali"][0],
            mobile=PEOPLE["ali"][3],
            position_title="کارشناس حسابداری",
            department="مالی",
            workplace_id="wpl_hq",
            start_date=working_day(16),
            **team,
        )
        self.invite_and_claim(hires["ali"], "ali")
        self.profile("ali")
        contract_id, sha = self.contract(hires["ali"], 170_000_000)
        self.employee_signs("ali", contract_id, sha)
        self.call(
            "javad",
            "POST",
            f"/v1/new-hires/{hires['ali']}/equipment",
            201,
            json={"kind": "laptop", "description": "لپ‌تاپ Lenovo T14", "serial_no": "PF-3K21"},
        )

        # 3. an offer waiting for an answer
        hires["parisa"] = self.hire(
            name_fa="پریسا نادری",
            mobile="09135550011",
            position_title="کارشناس بازاریابی",
            department="فروش",
            workplace_id="wpl_hq",
            start_date=working_day(25),
            manager_user_id=self.uid("karimi"),
        )
        offer = self.call(
            "sara",
            "POST",
            f"/v1/new-hires/{hires['parisa']}/offers",
            201,
            json={
                "summary": {"message": "خوشحال می‌شویم به تیم بازاریابی بپیوندید."},
                "compensation": {"monthly_wage": {"amount": 210_000_000, "currency": "IRR"}},
            },
        )
        self.call("sara", "POST", f"/v1/offers/{offer['id']}/send", json={})

        # 4. a withdrawal: the driver did not come
        hires["behzad"] = self.hire(
            name_fa="بهزاد امیری",
            mobile="09125557788",
            position_title="راننده‌ی پخش",
            department="انبار",
            workplace_id="wpl_wh",
            start_date=working_day(5),
        )
        self.call("sara", "POST", f"/v1/new-hires/{hires['behzad']}/invite", json={})
        self.call(
            "sara", "POST", f"/v1/new-hires/{hires['behzad']}/withdraw", json={"reason": "no_show"}
        )

        # 5. in her second month: HR registered her after she started (Pazira warns and keeps
        #    the dates), both signed, HR, IT and the manager have done their tasks; her 30-day
        #    check-in is open and her probation review comes due
        hires["samaneh"] = self.hire(
            name_fa=PEOPLE["samaneh"][0],
            mobile=PEOPLE["samaneh"][3],
            position_title="کارشناس انبار",
            department="انبار",
            workplace_id="wpl_wh",
            start_date=working_day(-32),
            **team,
        )
        self.invite_and_claim(hires["samaneh"], "samaneh")
        self.profile("samaneh")
        contract_id, sha = self.contract(hires["samaneh"], 150_000_000)
        self.employee_signs("samaneh", contract_id, sha)
        self.employer_signs(contract_id, sha)
        tasks = self.call("sara", "GET", "/v1/tasks", params={"new_hire_id": hires["samaneh"]})
        done = [t["id"] for t in tasks["items"] if t["owner_role"] in {"hr", "it", "manager"}]
        self.call("sara", "POST", "/v1/tasks/bulk", json={"task_ids": done, "action": "done"})

        # 6. warehouse staff starting together, imported from a CSV: they fill their details in
        #    the portal, HR approves their contracts and sends them in one bulk send later
        self.line_staff(hires)

        # 7. the organisation's own fixed-term template: version 1 approved by legal reviewers,
        #    version 2 (new working days) waiting for review
        self.own_template()
        return hires

    def line_staff(self, hires: dict[str, str]) -> None:
        start = working_day(20)
        rows = [("omid", "انباردار"), ("nazanin", "کارشناس انبار")]
        csv = "نام,موبایل,عنوان شغل,واحد,محل کار,تاریخ شروع,نوع همکاری,مدیر\n" + "".join(
            f"{PEOPLE[who][0]},{PEOPLE[who][3]},{title},انبار,انبار کرج,{start},موقت,"
            f"{self.people['karimi'].email}\n"
            for who, title in rows
        )
        job = self.call(
            "sara",
            "POST",
            "/v1/new-hires/import",
            files={"file": ("line-staff.csv", csv.encode(), "text/csv")},
            data={"dry_run": "false"},
        )
        for (who, _), hire_id in zip(rows, job["created_new_hire_ids"], strict=True):
            hires[who] = hire_id
            self.invite_and_claim(hire_id, who)
            self.profile(who)
            self.approved_contract(hire_id, 150_000_000)

    def own_template(self) -> None:
        base = next(
            t
            for t in self.call("sara", "GET", "/v1/base-templates")["items"]
            if t["kind"] == "temporary"
        )
        own = self.call(
            "sara",
            "POST",
            "/v1/contract-templates",
            201,
            json={"base_template_id": base["id"], "name": "قرارداد کار موقت آریا"},
        )
        first = self.call("sara", "GET", f"/v1/template-versions/{own['versions'][0]['id']}")
        clauses: list[dict[str, Any]] = []
        for clause in first["clauses"]:
            if clause["id"] == "confidentiality":
                longer = clause["body"].replace("و پس از آن", "و تا دو سال پس از آن")
                clauses.append({**clause, "body": longer})
            else:
                clauses.append(clause)
            if clause["id"] == "hours":
                clauses.append(REMOTE_WORK)
        self.revise(first, clauses)
        self.approve_seed_template(first["id"])
        second = self.call("sara", "POST", f"/v1/contract-templates/{own['id']}/versions", 201)
        changes = {
            "remote_work": ("یک روز", "دو روز"),
            "hours": ("ساعت در هفته است", "ساعت در هفته، از شنبه تا چهارشنبه، است"),
        }
        self.revise(
            second,
            [
                {**c, "body": c["body"].replace(*changes[c["id"]])} if c["id"] in changes else c
                for c in second["clauses"]
            ],
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--core", default="http://localhost:8080")
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--mailpit", default="http://localhost:8025")
    parser.add_argument("--web", default="http://localhost:3000", help="the console (redirects)")
    parser.add_argument("--portal", default="http://localhost:3002/welcome", help="the portal")
    parser.add_argument("--password", default="Pazira-Demo-Pass-2026")
    parser.add_argument("--domain", default="pazira.localhost")
    parser.add_argument("--ops-email", default="ops@pazira.localhost", help="in CORE_STAFF_EMAILS")
    parser.add_argument(
        "--env",
        metavar="PERSON",
        choices=sorted(PEOPLE),
        help="seed nothing; print TOKEN=… and ORG=… for that seeded person (make token)",
    )
    args = parser.parse_args()
    cfg = Config(
        args.core,
        args.api,
        args.mailpit,
        args.web,
        args.portal,
        args.password,
        args.domain,
        args.ops_email,
    )

    if args.env:
        name, role, _, _ = PEOPLE[args.env]
        person = sign_in(cfg, args.env, f"{args.env}@{cfg.domain}", name)
        org_id = next(
            (str(o["id"]) for o in me(cfg, person).get("orgs") or [] if o.get("name") == ORG_NAME),
            "",
        )
        if role is not None and not org_id:
            raise SystemExit(f"{args.env}@{cfg.domain} is not in {ORG_NAME}; run make seed-demo")
        client, scope = (
            ("pazira-portal", PORTAL_SCOPES) if role is None else ("pazira", STAFF_SCOPES)
        )
        print(f"TOKEN={access_token(cfg, person, client, scope)}\nORG={org_id}")
        return

    people = {
        k: sign_in(cfg, k, f"{k}@{cfg.domain}", name) for k, (name, _, _, _) in PEOPLE.items()
    }
    for k, (_, _, _, mobile) in PEOPLE.items():
        if mobile:
            add_mobile(cfg, people[k], mobile)
    org_id = organisation(cfg, people["owner"])
    for k, (_, role, roles, _) in PEOPLE.items():
        if role not in (None, "owner"):
            join(cfg, people["owner"], org_id, people[k], str(role))
            if roles:
                give_roles(cfg, people["owner"], org_id, people[k], roles)
    ops = sign_in(cfg, "ops", cfg.ops_email, "عملیات رسانا")
    set_plan(ops, org_id)
    story = Story(cfg, org_id, people)
    if story.call("sara", "GET", "/v1/new-hires").get("items"):
        print(f"seed skipped: {ORG_NAME} ({org_id}) already has new hires")
        return
    publish_pack(cfg, ops)
    hires = story.tell()
    print(f"seeded {ORG_NAME} ({org_id}): {len(hires)} new hires; sign in as sara@{cfg.domain}")


if __name__ == "__main__":
    main()
