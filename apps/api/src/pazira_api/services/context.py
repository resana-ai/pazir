"""Request context for services: tenant session, Core client, encryption, clock and who is acting.

Routers depend on :func:`org_ctx` (HR panel and API keys, ``X-Resana-Org``) or
:func:`portal_ctx` (the new hire's own portal, no org header — the person is resolved from the
token and bound to exactly one new-hire record).
"""

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.db import SessionMaker, set_tenant
from pazira_api.errors import Problem
from pazira_api.events.outbox import audit, emit
from pazira_api.platform import Platform, get_platform
from pazira_api.ratelimit import Counter
from pazira_api.receipts import check_receipt, transaction
from pazira_api.security import Principal, current_principal
from pazira_api.settings import Settings
from pazira_api.storage import Vault
from pazira_common.crypto import FieldCipher, contact_key

PRODUCT_RELATIONS = (
    "owner",
    "admin",
    "pazira_people_ops",
    "pazira_legal_reviewer",
    "pazira_signatory",
    "pazira_sensitive_reader",
    "member",
)
HUMAN_ONLY_TITLE = "Only a person can do this"


@dataclass(frozen=True)
class Access:
    relations: frozenset[str] = frozenset()

    @property
    def admin(self) -> bool:
        return bool({"owner", "admin"} & self.relations)

    @property
    def hr(self) -> bool:
        return self.admin or "pazira_people_ops" in self.relations

    @property
    def legal(self) -> bool:
        return "pazira_legal_reviewer" in self.relations

    @property
    def signatory(self) -> bool:
        return "pazira_signatory" in self.relations

    @property
    def sensitive(self) -> bool:
        """Named sensitive-document reader; deliberately not implied by owner or admin."""
        return "pazira_sensitive_reader" in self.relations

    @property
    def member(self) -> bool:
        return bool(self.relations)


async def resolve_access(platform: Platform, principal: Principal) -> Access:
    if principal.org_id is None:
        return Access()
    held = set()
    for relation in PRODUCT_RELATIONS:
        if await platform.authz_check(
            subject=principal.subject, relation=relation, object=f"org:{principal.org_id}"
        ):
            held.add(relation)
    return Access(frozenset(held))


@dataclass
class Ctx:
    session: AsyncSession
    platform: Platform
    settings: Settings
    vault: Vault
    counter: Counter
    principal: Principal
    access: Access
    tenant_id: str
    now: datetime
    ip: str | None = None
    user_agent: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    sessionmaker: SessionMaker | None = None  # for writes that must survive a rolled-back request

    @property
    def actor(self) -> str:
        return self.principal.sub

    @property
    def cipher(self) -> FieldCipher:
        return FieldCipher(self.settings.secret_bytes)

    def enc(self, value: str) -> str:
        return self.cipher.encrypt(self.tenant_id, value)

    def dec(self, token: str) -> str:
        return self.cipher.decrypt(self.tenant_id, token)

    def key_of(self, value: str) -> str:
        return contact_key(self.settings.secret_bytes, self.tenant_id, value)

    def human_only(self) -> None:
        if self.principal.is_agent:
            raise Problem(403, "requires-human", HUMAN_ONLY_TITLE)

    def require_hr(self) -> None:
        if not self.access.hr:
            raise Problem(403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"])

    def require_admin(self) -> None:
        if not self.access.admin:
            raise Problem(403, "forbidden", "Not allowed", required_relation=["owner", "admin"])

    def require_legal(self) -> None:
        if not self.access.legal:
            raise Problem(
                403, "forbidden", "Not allowed", required_relation=["pazira_legal_reviewer"]
            )

    def require_sensitive(self) -> None:
        if not self.access.sensitive:
            raise Problem(
                403, "sensitive-access-denied", "Not a named reader of sensitive documents"
            )

    def audit(self, action: str, target: str, **details: Any) -> None:
        audit(
            self.session,
            tenant_id=self.tenant_id,
            actor=self.actor,
            agent=self.principal.agent,
            action=action,
            target=target,
            details=details,
        )

    def emit(self, type: str, subject: str, data: dict[str, Any], key: str) -> str:
        """Every public event must be in the catalog and match its schema (ids and enums only)."""
        from pazira_api.events.catalog import EVENTS

        EVENTS[type].model_validate(data)
        return emit(
            self.session, type=type, subject=subject, data=data, tenant_id=self.tenant_id, key=key
        )


def request_clock(request: Request) -> datetime:
    clock: Callable[[], datetime] | None = getattr(request.app.state, "clock", None)
    return clock() if clock else datetime.now(UTC)


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def org_ctx(scope: str, *, human_only: bool = False) -> Callable[..., AsyncIterator[Ctx]]:
    """Scope + organisation membership; finer checks (HR, legal, manager-of…) in the service."""

    async def dependency(
        request: Request,
        principal: Annotated[Principal, Depends(current_principal)],
        platform: Annotated[Platform, Depends(get_platform)],
    ) -> AsyncIterator[Ctx]:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if human_only and principal.is_agent:
            raise Problem(403, "requires-human", HUMAN_ONLY_TITLE)
        if principal.org_id is None:
            raise Problem(400, "org-required", "Organization header required")
        access = await resolve_access(platform, principal)
        if not access.member:
            raise Problem(403, "forbidden", "Not allowed", required_relation=["member"])
        state = request.app.state
        async with transaction(request) as session:
            await set_tenant(session, principal.org_id)
            ctx = Ctx(
                session=session,
                platform=platform,
                settings=state.settings,
                vault=state.vault,
                counter=state.counter,
                principal=principal,
                access=access,
                tenant_id=principal.org_id,
                now=request_clock(request),
                ip=_client_ip(request),
                user_agent=request.headers.get("user-agent", "")[:300] or None,
                sessionmaker=state.sessionmaker,
            )

            await check_receipt(request, ctx)
            yield ctx

    dependency.__dict__["uses_tenant_receipt"] = True
    return dependency


@dataclass
class PortalCtx(Ctx):
    new_hire_id: str = ""


def portal_ctx(
    scope: str, *, consent: bool = True, claimed: bool = True
) -> Callable[..., AsyncIterator[PortalCtx]]:
    """The new hire's own context. ``claimed=False`` is only for ``/v1/portal/claim``."""

    async def dependency(
        request: Request,
        principal: Annotated[Principal, Depends(current_principal)],
        platform: Annotated[Platform, Depends(get_platform)],
    ) -> AsyncIterator[PortalCtx]:
        from pazira_api.models import NewHire

        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if principal.is_agent:
            raise Problem(403, "requires-human", HUMAN_ONLY_TITLE)
        state = request.app.state
        async with transaction(request) as session:
            new_hire = None
            if claimed:
                # find the person's record across organisations, then bind the session to it
                await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
                new_hire = (
                    await session.scalars(
                        select(NewHire)
                        .where(
                            NewHire.resana_user_id == principal.sub,
                            NewHire.claimed_at.is_not(None),
                            NewHire.status != "withdrawn",
                        )
                        .order_by(NewHire.claimed_at.desc(), NewHire.id.desc())
                        .limit(1)
                    )
                ).first()
                await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
                if new_hire is None:
                    raise Problem(404, "not-found", "No onboarding is linked to this account")
                await set_tenant(session, new_hire.tenant_id)
                if consent and new_hire.consented_at is None:
                    raise Problem(403, "consent-required", "Consent is required first")
            ctx = PortalCtx(
                session=session,
                platform=platform,
                settings=state.settings,
                vault=state.vault,
                counter=state.counter,
                principal=principal,
                access=Access(),
                tenant_id=new_hire.tenant_id if new_hire else "",
                now=request_clock(request),
                ip=_client_ip(request),
                user_agent=request.headers.get("user-agent", "")[:300] or None,
                sessionmaker=state.sessionmaker,
                new_hire_id=new_hire.id if new_hire else "",
            )

            await check_receipt(request, ctx, portal=ctx.new_hire_id)
            yield ctx

    # Only a claimed portal has a known tenant and employee before the action.
    dependency.__dict__["uses_tenant_receipt"] = claimed
    return dependency
