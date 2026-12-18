"""HTTP client for the Resana Core Platform API (/platform/v1): client-credentials auth, timeouts,
bounded retries, and the mapping between Core's resources and what Pazira needs.

Every call names the organisation it is about with ``X-Resana-Org``. Message copy is declared in
Pazira's manifest (``notifications:``) and Core renders and delivers it (in-app, e-mail, SMS).
PDFs are rendered by Core ``documents`` from HTML Pazira builds; labour-law packs and official
holidays come from Core's reference data.
"""

from pazira_api.platform.paths import seg
import hashlib
import html
import time
import uuid
from datetime import date
from typing import Any

import anyio
import httpx
import structlog

from pazira_api.domain.extract import fields_from_text
from pazira_api.errors import Problem
from pazira_api.observability import PLATFORM_SCOPE_MISSING
from pazira_api.platform.models import (
    Entitlements,
    Notification,
    OrgMember,
    OtpChallenge,
    PlatformUser,
    PolicyDecision,
    StoredFile,
    Upload,
    WebhookDelivery,
    WebhookSubscription,
)
from pazira_api.platform.topics import topic_of
from pazira_api.settings import Settings
from pazira_common.jalali import to_jalali

log = structlog.get_logger()

_RETRYABLE = {502, 503, 504}
_OUTCOMES = {"delivered", "failed", "retrying"}

# Core answers a person can act on, as Pazira's own problems; anything else is Core being
# unavailable
_PASSED_ON = {
    "rate_limited": (429, "rate-limited", "Too many requests"),
    "quota_exceeded": (402, "plan-limit-reached", "Plan limit reached"),
    "undeliverable": (422, "undeliverable", "No verified phone or e-mail to send to"),
    "consent_required": (403, "consent-required", "The person has not given consent"),
    # the organisation was closed in Core (core.org.closed): final, never retried
    "org_closed": (409, "org-closed", "The organisation was closed"),
    # Pazira is not installed for the organisation in Resana (an owner or admin installs it
    # there): final until then, never retried
    "org_not_installed": (409, "not-installed", "Pazira is not installed for this organisation"),
}


# what Pazira takes from a hire record (Core ``GET /products/{product}/hires/{ref_id}``)
_HIRE_FIELDS = (
    "name",
    "mobile",
    "email",
    "position_title",
    "start_date",
    "department",
    "employment_type",
    "resana_user_id",
    "consent_grant_id",
)


def _upstream_problem(exc: Exception) -> dict[str, Any]:
    """Status and RFC 9457 type/code/title of Core's answer, for the log (never the detail, which
    may quote input)."""
    if not isinstance(exc, httpx.HTTPStatusError):
        return {}
    answer: dict[str, Any] = {"status": exc.response.status_code}
    try:
        body = exc.response.json()
    except ValueError:
        return answer
    if isinstance(body, dict):
        for name in ("type", "code", "title"):
            if isinstance(body.get(name), str):
                answer[f"upstream_{name}"] = body[name][:120]
        errors = body.get("errors") or body.get("detail")
        if isinstance(errors, list):
            answer["upstream_fields"] = [
                ".".join(str(p) for p in e.get("loc", []))
                for e in errors[:5]
                if isinstance(e, dict)
            ]
    return answer


def _problem_of(exc: Exception, upstream: dict[str, Any]) -> Problem:
    code = str(upstream.get("upstream_code") or "").lower().removeprefix("core_")
    if code in _PASSED_ON:
        status, slug, title = _PASSED_ON[code]
        extra: dict[str, Any] = {}
        if isinstance(exc, httpx.HTTPStatusError) and exc.response.headers.get("retry-after"):
            extra["retry_after"] = exc.response.headers["retry-after"]
        return Problem(status, slug, title, **extra)
    return Problem(503, "upstream-unavailable", "Resana Core is unavailable")


def _org_of(object_: str) -> str | None:
    return object_.removeprefix("org:") if object_.startswith("org:") else None


def html_from_lines(title: str, lines: list[str]) -> str:
    """A minimal right-to-left HTML page for documents that are lists of lines."""
    body = "".join(f"<p>{html.escape(str(line))}</p>" for line in lines)
    return (
        '<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">'
        f"<title>{html.escape(title)}</title></head><body>{body}</body></html>"
    )


def audit_actor(actor: str, agent: str | None) -> dict[str, str]:
    """Core's audit actor: a person, an agent acting for one, a service account or Pazira's own
    jobs."""
    if agent:
        return {"type": "agent", "id": agent, "on_behalf_of": actor}
    if actor.startswith("usr_"):
        return {"type": "user", "id": actor}
    if actor.startswith("service:"):
        return {"type": "service", "id": actor.removeprefix("service:")}
    return {"type": "system", "id": actor or "pazira"}


def _topic(notification: Notification) -> dict[str, str]:
    """The topic a person's own choices in Core go by; only a person with an account has any."""
    topic = topic_of(notification.template) if notification.recipient.user_id else None
    return {"topic": topic} if topic else {}


class HttpPlatform:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._settings = settings
        self._http = httpx.AsyncClient(
            base_url=str(settings.platform_api_url).rstrip("/"),
            timeout=settings.platform_timeout_seconds,
            transport=transport,
            headers={"User-Agent": "pazira-api"},
        )
        self._token: str | None = None
        self._token_expires = 0.0
        self._lock = anyio.Lock()
        # membership and relation answers change rarely: cache them briefly per pod (handbook §6.5)
        self._authz_cache: dict[tuple[str, str, str], tuple[bool, float]] = {}

    async def _service_token(self) -> str:
        async with self._lock:
            if self._token and time.monotonic() < self._token_expires - 60:
                return self._token
            token_url = self._settings.platform_token_url
            if token_url is None:
                raise Problem(
                    503, "upstream-unavailable", "Resana Core is unavailable", detail="no token url"
                )
            try:
                response = await self._http.post(
                    str(token_url),
                    data={"grant_type": "client_credentials", "scope": "platform"},
                    auth=(
                        self._settings.platform_client_id,
                        self._settings.platform_client_secret.get_secret_value(),
                    ),
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                log.warning("platform_token_failed", error=type(exc).__name__)
                raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
            body = response.json()
            self._token = str(body["access_token"])
            self._token_expires = time.monotonic() + float(body.get("expires_in", 300))
            return self._token

    async def _call(
        self,
        method: str,
        path: str,
        *,
        idempotent: bool | None = None,
        org: str | None = None,
        idempotency_key: str | None = None,
        **kwargs: Any,
    ) -> Any:
        """One Platform API call. ``org`` goes in Core's ``X-Resana-Org`` header; every POST
        carries an ``Idempotency-Key`` (the caller's, or a fresh one reused across retries)."""
        retries = (
            2
            if (idempotent if idempotent is not None else method in {"GET", "PUT", "DELETE"})
            else 0
        )
        extra_headers = dict(kwargs.pop("headers", {}))  # kept for every retry
        if org:
            extra_headers["X-Resana-Org"] = org
        if idempotency_key:
            extra_headers["Idempotency-Key"] = idempotency_key
        elif method == "POST":
            extra_headers["Idempotency-Key"] = uuid.uuid4().hex
        for attempt in range(retries + 1):
            try:
                response = await self._send(method, path, extra_headers, **kwargs)
                if response.status_code in _RETRYABLE and attempt < retries:
                    await anyio.sleep(0.2 * 2**attempt)
                    continue
                if response.status_code == 404:
                    raise Problem(404, "not-found", "Not found")
                response.raise_for_status()
                return response.json() if response.content else None
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if attempt < retries and isinstance(exc, httpx.TransportError):
                    await anyio.sleep(0.2 * 2**attempt)
                    continue
                upstream = _upstream_problem(exc)
                log.warning(
                    "platform_call_failed",
                    method=method,
                    path=path,
                    error=type(exc).__name__,
                    **upstream,
                )
                raise _problem_of(exc, upstream) from exc
        raise AssertionError("unreachable")  # pragma: no cover

    async def _send(
        self, method: str, path: str, extra_headers: dict[str, str], **kwargs: Any
    ) -> httpx.Response:
        """The request with Pazira's service token. Core checks a scope on every route and a
        token's scopes are fixed when it is issued: on ``insufficient_scope`` Pazira asks once for
        a new token (Core may have reloaded Pazira's manifest since), then reports the missing
        scope."""
        for fresh in (False, True):
            token = await self._service_token()
            response = await self._http.request(
                method,
                path,
                headers={"Authorization": f"Bearer {token}", **extra_headers},
                **kwargs,
            )
            challenge = response.headers.get("www-authenticate", "")
            if response.status_code != 403 or 'error="insufficient_scope"' not in challenge:
                return response
            if fresh:
                needed = challenge.partition('scope="')[2].partition('"')[0]
                log.error("platform_scope_missing", method=method, path=path, scope=needed)
                PLATFORM_SCOPE_MISSING.labels(scope=needed).inc()
                return response
            async with self._lock:
                if self._token == token:
                    self._token = None
        raise AssertionError("unreachable")  # pragma: no cover

    # --- identity, organisations, authorisation -----------------------------------------------

    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool:
        key = (subject, relation, object)
        cached = self._authz_cache.get(key)
        if cached and cached[1] > time.monotonic():
            return cached[0]
        body = await self._call(
            "POST",
            "/authz/check",
            idempotent=True,
            org=_org_of(object),
            json={"subject": subject, "relation": relation, "object": object},
        )
        allowed = bool(body["allowed"])
        self._authz_cache[key] = (allowed, time.monotonic() + self._settings.authz_cache_seconds)
        if len(self._authz_cache) > 10_000:
            self._authz_cache.clear()
        return allowed

    async def authz_write(self, *, subject: str, relation: str, object: str) -> None:
        self._authz_cache.pop((subject, relation, object), None)
        await self._call(
            "POST",
            "/authz/relations",
            idempotent=True,
            org=_org_of(object),
            json={"subject": subject, "relation": relation, "object": object},
        )

    async def authz_delete(self, *, subject: str, relation: str, object: str) -> None:
        self._authz_cache.pop((subject, relation, object), None)
        await self._call(
            "DELETE",
            "/authz/relations",
            org=_org_of(object),
            json={"subject": subject, "relation": relation, "object": object},
        )

    async def get_user(self, user_id: str) -> PlatformUser:
        body = await self._call("GET", f"/users/{seg(user_id.removeprefix('user:'))}")
        # only a verified mobile counts (same-mobile checks, signing codes)
        phone = body.get("phone") if body.get("phone_verified") else None
        return PlatformUser(
            id=str(body["id"]),
            name=str(body.get("name") or ""),
            email=body.get("email"),
            phone=phone,
            locale="en" if body.get("locale") == "en" else "fa",
            orgs=[
                {"id": o["id"], "name": o.get("name") or "", "role": o.get("role")}
                for o in body.get("orgs") or []
            ],
        )

    async def org_members(self, org_id: str) -> list[OrgMember]:
        body = await self._call("GET", f"/orgs/{seg(org_id)}/members", org=org_id)
        return [
            OrgMember(
                user_id=str(m["user_id"]),
                name=str(m.get("name") or ""),
                role=str(m.get("role") or "member"),
                department=m.get("department"),
                email=m.get("email"),
                title=m.get("title"),
                avatar_url=m.get("avatar_url"),
            )
            for m in body["items"]
            if m.get("status", "active") == "active"
        ]

    async def send_otp(self, *, destination: str, purpose: str, binding: str) -> OtpChallenge:
        body = await self._call(
            "POST",
            "/otp",
            json={
                "destination": destination,
                "purpose": purpose,
                "binding": hashlib.sha256(binding.encode()).hexdigest(),
                "locale": "fa",
            },
        )
        return OtpChallenge(
            id=str(body.get("otp_id") or body["id"]),
            expires_at=body["expires_at"],
            destination_masked=str(body.get("destination_masked") or ""),
        )

    async def verify_otp(self, *, otp_id: str, code: str) -> str | None:
        try:
            body = await self._call(
                "POST", f"/otp/{seg(otp_id)}/verify", idempotent=True, json={"code": code}
            )
        except Problem as exc:
            if exc.status == 404:
                return None
            raise
        return body.get("step_up_token") if body and body.get("verified") else None

    # --- comms -----------------------------------------------------------------------------------

    async def notify(self, notification: Notification) -> str:
        """One message through Core: Core renders the template Pazira declares in its manifest
        (``notifications:`` in ``deploy/resana/product.yaml``) in the recipient's language and
        delivers it in-app, by e-mail or SMS, honouring quiet hours."""
        recipient = notification.recipient
        body = await self._call(
            "POST",
            "/notifications",
            idempotent=bool(notification.idempotency_key),
            org=notification.org_id,
            idempotency_key=notification.idempotency_key,
            json={
                "recipient": {
                    k: v
                    for k, v in {
                        "user_id": recipient.user_id,
                        "phone": recipient.phone,
                        "email": recipient.email,
                        "locale": recipient.locale,
                    }.items()
                    if v
                },
                "template": notification.template,
                "data": notification.data,
                "channels": list(notification.channels),
                "org_id": notification.org_id,
                "respect_quiet_hours": notification.respect_quiet_hours,
            }
            | _topic(notification),
        )
        return str((body or {}).get("id") or "")

    # --- files and documents ---------------------------------------------------------------------

    async def create_upload(
        self, *, filename: str, content_type: str, size: int, purpose: str, org_id: str | None
    ) -> Upload:
        body = await self._call(
            "POST",
            "/files",
            org=org_id,
            json={
                "filename": filename,
                "content_type": content_type,
                "size": size,
                "purpose": purpose,
            },
        )
        return Upload(
            file_id=str(body["file_id"]),
            upload_url=str(body["upload_url"]),
            expires_at=body["expires_at"],
        )

    async def upload_file(
        self, *, content: bytes, filename: str, content_type: str, purpose: str, org_id: str | None
    ) -> StoredFile:
        """Hand bytes to Core ``files`` in one call; Core scans them and answers the verdict."""
        body = await self._call(
            "POST",
            "/files/direct",
            org=org_id,
            files={"file": (filename, content, content_type)},
            data={"purpose": purpose, **({"org_id": org_id} if org_id else {})},
        )
        scan = str(body.get("scan") or "pending")
        return StoredFile(
            file_id=str(body["file_id"]),
            scan=scan if scan in {"clean", "infected"} else "pending",
        )

    async def download_file(self, file_id: str) -> bytes:
        # a link for this server (``for=service``): on Core's CORE_INTERNAL_URL where Core has one,
        # since the public origin people's browsers use may not be reachable from here
        body = await self._call(
            "GET", f"/files/{seg(file_id)}/url", params={"ttl": 60, "for": "service"}
        )
        url = str(body["url"])
        try:
            response = await self._http.get(url)
        except httpx.TransportError as exc:
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        if response.status_code == 404:
            raise Problem(404, "not-found", "Not found")
        if response.status_code >= 400:
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable")
        return response.content

    async def file_url(self, file_id: str, *, ttl_seconds: int = 60) -> str:
        """A signed link for a person's browser, on Core's public origin."""
        body = await self._call(
            "GET", f"/files/{seg(file_id)}/url", params={"ttl": max(ttl_seconds, 30)}
        )
        return str(body["url"])

    async def delete_file(self, file_id: str) -> None:
        await self._call("DELETE", f"/files/{seg(file_id)}")

    async def parse_document(
        self, *, file_id: str, kind: str, retain: bool = True
    ) -> dict[str, Any]:
        """Core reads the text (PDF text layer or OCR); Pazira's rules find the fields."""
        body: dict[str, Any] = await self._call(
            "POST",
            "/documents/parse",
            idempotent=True,
            json={"file_id": file_id, "kind": kind, "retain": retain, "locale": "fa"},
            timeout=self._settings.platform_document_timeout_seconds,  # a scan goes through OCR
        )
        text = "\n".join(str(p) for p in body.get("pages") or [])
        fields, confidence = fields_from_text(kind, text, method=str(body.get("method") or ""))
        return {
            "kind": kind,
            "fields": fields,
            "confidence": confidence,
            "status": body.get("status"),
        }

    async def render_document(
        self, *, template: str, data: dict[str, Any], fmt: str = "pdf"
    ) -> str:
        page = data.get("html") or html_from_lines(
            template, [str(x) for x in data.get("lines", [])]
        )
        title = str(data.get("title") or template)
        # no content-derived Idempotency-Key: Pazira deletes Core's copy once it has the PDF, so
        # a later render of the same page must make a new file (retries of this call reuse one)
        body = await self._call(
            "POST",
            "/documents/render",
            idempotent=True,
            org=data.get("org_id"),
            json={"html": page, "title": title, "format": fmt},
            timeout=self._settings.platform_document_timeout_seconds,
        )
        return str(body["file_id"])

    # --- consent and privacy ---------------------------------------------------------------------

    async def create_grant(
        self, *, subject: str, org_id: str, purpose: str, data: list[str], key: str | None = None
    ) -> str:
        """The person's consent, recorded in Core for ``org_id``: Core keeps it and tells other
        products (and the person's Resana account) what Pazira may use."""
        body = await self._call(
            "POST",
            "/grants",
            org=org_id,
            idempotency_key=key,
            json={
                "subject": subject if ":" in subject else f"user:{subject}",
                "org_id": org_id,
                "purpose": purpose,
                "data": data,
            },
        )
        return str(body.get("grant_id") or body["id"])

    async def revoke_grant(self, grant_id: str, *, org_id: str | None = None) -> None:
        await self._call("DELETE", f"/grants/{seg(grant_id)}", org=org_id)

    async def report_dsr_result(
        self, *, dsr_id: str, status: str, export_file_id: str | None = None
    ) -> None:
        await self._call(
            "POST",
            f"/dsr/{seg(dsr_id)}/result",
            idempotent=True,
            json={
                "product": "pazira",
                "status": status,
                "export_file_id": export_file_id,
                "summary": {"export_file_id": export_file_id} if export_file_id else {},
            },
        )

    async def record_audit(self, event: dict[str, Any]) -> None:
        """One line of the organisation's tamper-evident audit log in Core (``POST
        /audit/events``) from an outbox ``core.audit.recorded`` event; the event id goes into
        ``meta`` so a line written twice by a relay retry is recognisable."""
        data = event["data"]
        await self._call(
            "POST",
            "/audit/events",
            idempotent=True,
            org=event.get("tenantid"),
            idempotency_key=str(event["id"]),
            json={
                "actor": audit_actor(str(data.get("actor") or ""), data.get("agent")),
                "action": str(data["action"]),
                "subject": data.get("target"),
                "meta": {**(data.get("details") or {}), "event_id": event["id"]},
            },
        )

    # --- billing ---------------------------------------------------------------------------------

    async def entitlements(self, org_id: str) -> Entitlements:
        body = await self._call("GET", "/entitlements", org=org_id)
        limits = {
            str(k): -1 if v is None else int(v) for k, v in (body.get("limits") or {}).items()
        }
        # Core lists the flags the plan turns on; counts are in ``limits`` (-1: no cap)
        return Entitlements(
            plan=str(body.get("plan") or ""),
            limits=limits,
            features=sorted(str(f) for f in body.get("features") or []),
            usage={str(k): int(v) for k, v in (body.get("usage") or {}).items()},
        )

    async def report_usage(
        self, *, org_id: str, metric: str, quantity: int, idempotency_key: str
    ) -> None:
        await self._call(
            "POST",
            "/usage",
            idempotent=True,
            org=org_id,
            idempotency_key=idempotency_key,
            json={"unit": metric, "quantity": quantity},
        )

    # --- agents ----------------------------------------------------------------------------------

    async def policy_check(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        org_id: str | None,
        arguments: dict[str, Any],
        run_id: str | None,
    ) -> PolicyDecision:
        """``arguments``: the tool's arguments as they arrived. A person's yes counts only for the
        content they approved, and with ``run_id`` only for that run."""
        body = await self._call(
            "POST",
            "/policies/check",
            # not retried: the check that sees a person's one-time yes uses it up
            idempotent=False,
            org=org_id,
            json={
                "agent": agent,
                "subject": on_behalf_of,
                "action": action,
                "org_id": org_id,
                "arguments": arguments,
                "run_id": run_id,
            },
        )
        decision: PolicyDecision = body["decision"]
        return decision

    async def request_approval(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        payload: dict[str, Any],
        org_id: str | None,
        summary: dict[str, str] | None = None,
        review_url: str | None = None,
    ) -> str:
        """``payload`` is what the yes will cover: the same object ``policy_check`` sends as
        ``arguments``. What a person reads goes in ``summary``."""
        body = await self._call(
            "POST",
            "/approvals",
            org=org_id,
            idempotency_key=str(payload.get("idempotency_key") or "") or None,
            json={
                "product": "pazira",
                "agent": agent,
                "subject": on_behalf_of,
                "action": action,
                "payload": payload,
                "org_id": org_id,
                "summary": summary,
                "review_url": review_url,
            },
        )
        return str(body["id"])

    # --- products and reference data -------------------------------------------------------------

    async def active_products(self, org_id: str) -> list[str]:
        """The products the organisation uses (installed for it in Resana)."""
        body = await self._call("GET", "/products", org=org_id, params={"status": "active"})
        return [str(item["id"]) for item in body["items"]]

    async def handoff_document(
        self, *, user_id: str, product: str, file_id: str, purpose: str
    ) -> str:
        body = await self._call(
            "POST",
            f"/products/{seg(product)}/handoffs",
            json={"user_id": user_id, "file_id": file_id, "purpose": purpose},
        )
        return str(body["redirect_url"])

    async def fetch_hire(self, *, product: str, ref_id: str, org_id: str) -> dict[str, Any] | None:
        """Minimal data of a hire another product recorded in Core (name, mobile, title, start
        date, department, employment type), read under the person's grant for Pazira."""
        try:
            body = await self._call("GET", f"/products/{seg(product)}/hires/{seg(ref_id)}", org=org_id)
        except Problem as exc:
            # unknown or expired, the person has not let Pazira read it, or the organisation does
            # not use Pazira (any more): nothing to start from
            if exc.status == 404 or exc.slug in {"consent-required", "not-installed", "org-closed"}:
                return None
            raise
        hire = {k: body.get(k) for k in _HIRE_FIELDS}
        # the previous Core's product gateway named these two differently (PAZIRA_LEGACY_HIRE_EVENTS)
        hire["mobile"] = hire["mobile"] or body.get("phone")
        hire["position_title"] = hire["position_title"] or body.get("role_title")
        return hire

    # --- AI layer and calendar --------------------------------------------------------------------

    async def rank_documents(
        self, *, org_id: str, query: str, documents: list[str], top_n: int
    ) -> list[tuple[int, float]] | None:
        """Core's ``/ai/rerank``: the documents ordered by relevance to the query (embedding
        cosine when a model answers, BM25 otherwise). ``None`` when Core cannot rank them."""
        try:
            body = await self._call(
                "POST",
                "/ai/rerank",
                org=org_id,
                idempotent=False,
                json={"query": query, "documents": documents, "top_n": top_n},
                timeout=self._settings.platform_ai_timeout_seconds,
            )
        except Problem as exc:
            log.warning("rerank_unavailable", error=exc.slug)
            return None
        return [(int(r["index"]), float(r["relevance_score"])) for r in body["results"]]

    async def register_prompt(self, prompt_id: str, spec: dict[str, Any]) -> None:
        """Register one of Pazira's prompts with Core's AI layer (``prompts/pazira/…``)."""
        prefix = "prompts/pazira/"
        if not prompt_id.startswith(prefix):
            raise Problem(404, "not-found", "Not found")
        name = prompt_id.removeprefix(prefix)
        await self._call("PUT", f"/ai/prompts/prompts/pazira/{seg(name)}", json=spec)

    async def run_prompt(
        self, *, prompt_id: str, payload: dict[str, Any], org_id: str, locale: str = "fa"
    ) -> dict[str, Any] | None:
        """Run a registered prompt through Core's AI layer; ``None`` when no model answers."""
        try:
            body = await self._call(
                "POST",
                "/ai/chat/completions",
                org=org_id,
                idempotent=False,
                json={
                    "prompt_id": prompt_id,
                    "input": payload,
                    "locale": locale,
                    "timeout_seconds": max(1, self._settings.platform_ai_timeout_seconds - 5),
                },
                timeout=self._settings.platform_ai_timeout_seconds,
            )
        except Problem as exc:
            log.warning("ai_unavailable", prompt_id=prompt_id, error=exc.slug)
            return None
        output = body.get("output")
        return dict(output) if isinstance(output, dict) else None

    async def calendar_action(
        self, *, org_id: str, action: str, body: dict[str, Any], idempotency_key: str | None = None
    ) -> dict[str, Any]:
        """``create_event``, ``update_event`` or ``cancel_event`` on Core's calendar; Core mails
        the attendees an invitation, an update or a cancellation."""
        result: dict[str, Any] = await self._call(
            "POST",
            f"/connectors/calendar/{seg(action)}",
            org=org_id,
            idempotency_key=idempotency_key,
            json=body,
        )
        return result

    async def labor_law_pack(self, *, as_of: date) -> dict[str, Any] | None:
        """The labour-law reference pack in force on ``as_of`` (Core ``admin`` reference data)."""
        try:
            body: dict[str, Any] = await self._call(
                "GET",
                "/reference/labor-law/packs",
                params={"as_of": as_of.isoformat(), "year": to_jalali(as_of).year},
            )
        except Problem as exc:
            if exc.status == 404:
                return None
            raise
        items = body.get("items") if "items" in body else [body]
        current = [p for p in items or [] if str(p.get("effective_from", "")) <= as_of.isoformat()]
        if not current:
            return None
        pack = max(current, key=lambda p: (str(p["effective_from"]), int(p.get("revision", 1))))
        return {
            "year": int(pack["year"]),
            "revision": int(pack.get("revision", 1)),
            "values": dict(pack["values"]),
            "source_ref": str(pack.get("source_ref") or pack.get("version") or ""),
            "effective_from": str(pack["effective_from"]),
        }

    async def official_holidays(self, *, year: int) -> list[dict[str, Any]]:
        """Days off of a Jalali year in Core's reference calendar: official, religious and sudden
        (a closure the government announces), with their Persian titles."""
        body = await self._call("GET", "/reference/holidays", params={"year": year})
        out: dict[str, dict[str, Any]] = {}
        for item in body["items"]:
            day = date.fromisoformat(str(item["date"]))
            out[day.isoformat()] = {
                "date": day.isoformat(),
                "title": str(item.get("title_fa") or item.get("title_en") or ""),
            }
        return [out[k] for k in sorted(out)]

    # --- customer webhooks -----------------------------------------------------------------------

    @staticmethod
    def _subscription(item: dict[str, Any]) -> WebhookSubscription:
        return WebhookSubscription(
            id=str(item["id"]),
            url=str(item["url"]),
            events=list(item.get("events") or []),
            active=str(item.get("status", "active")) == "active",
            created_at=item["created_at"],
        )

    @staticmethod
    def _delivery(item: dict[str, Any]) -> WebhookDelivery:
        outcome = str(item.get("outcome") or "")
        code = item.get("http_status", item.get("status"))
        code = int(code) if isinstance(code, int | str) and str(code).isdigit() else None
        if outcome not in _OUTCOMES:
            outcome = "delivered" if code is not None and 200 <= code < 300 else "failed"
        return WebhookDelivery(
            id=str(item["id"]),
            event_type=str(item.get("event") or item.get("event_type") or ""),
            status=outcome,
            attempts=int(item.get("attempts") or 0),
            last_status_code=code,
            at=item["at"],
        )

    async def webhooks_list(self, *, org_id: str) -> list[WebhookSubscription]:
        body = await self._call("GET", "/webhook-subscriptions", org=org_id)
        return [self._subscription(item) for item in body["items"]]

    async def webhook_create(
        self, *, org_id: str, url: str, events: list[str]
    ) -> WebhookSubscription:
        body = await self._call(
            "POST",
            "/webhook-subscriptions",
            org=org_id,
            json={"url": url, "events": events, "product": "pazira"},
        )
        return self._subscription(body)

    async def webhook_update(
        self, *, org_id: str, webhook_id: str, url: str | None, events: list[str] | None
    ) -> WebhookSubscription:
        patch = {k: v for k, v in {"url": url, "events": events}.items() if v is not None}
        body = await self._call(
            "PATCH", f"/webhook-subscriptions/{seg(webhook_id)}", org=org_id, json=patch
        )
        return self._subscription(body)

    async def webhook_delete(self, *, org_id: str, webhook_id: str) -> None:
        await self._call("DELETE", f"/webhook-subscriptions/{seg(webhook_id)}", org=org_id)

    async def webhook_test(self, *, org_id: str, webhook_id: str) -> WebhookDelivery:
        body = await self._call("POST", f"/webhook-subscriptions/{seg(webhook_id)}/test", org=org_id)
        return self._delivery(body)

    async def webhook_rotate_secret(self, *, org_id: str, webhook_id: str) -> str:
        body = await self._call(
            "POST", f"/webhook-subscriptions/{seg(webhook_id)}/rotate-secret", org=org_id
        )
        return str(body["secret"])

    async def webhook_deliveries(self, *, org_id: str, webhook_id: str) -> list[WebhookDelivery]:
        body = await self._call(
            "GET", f"/webhook-subscriptions/{seg(webhook_id)}/deliveries", org=org_id
        )
        return [self._delivery(item) for item in body["items"]]

    async def integration_call(
        self,
        *,
        org_id: str,
        provider: str,
        action: str,
        arguments: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> dict[str, Any] | None:
        """One action of a service the company connected in the previous Core's integrations hub
        (its mailbox; ``PAZIRA_LEGACY_MAILBOX``): Core v2 has no such route. ``None`` when the
        company has not connected it or the connection is not usable: there is nothing to do and
        nothing went wrong."""
        headers = {"X-Resana-Org": org_id}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            response = await self._http.post(
                f"/integrations/providers/{seg(provider)}/actions/{seg(action)}",
                json={"arguments": arguments},
                headers={"Authorization": f"Bearer {await self._service_token()}", **headers},
            )
        except httpx.HTTPError as exc:
            log.warning("integration_call_failed", provider=provider, error=type(exc).__name__)
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        if response.status_code in (404, 409):
            return None
        if response.status_code >= 400:
            log.warning(
                "integration_call_refused",
                provider=provider,
                action=action,
                status=response.status_code,
            )
            raise Problem(
                503, "upstream-unavailable", "Resana Core is unavailable", detail=provider
            )
        return dict(response.json().get("result") or {})

    async def aclose(self) -> None:
        await self._http.aclose()
