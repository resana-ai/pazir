from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

import jwt
from fastapi import Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from resana_core import scopes as core_scopes
from resana_core.errors import ProblemError, insufficient_scope, not_found
from resana_core.models import IdempotencyRecord, Membership, OAuthClient, Org, User
from resana_core.runtime import Runtime
from resana_core.services import installs


def runtime(request: Request) -> Runtime:
    rt: Runtime = request.app.state.rt
    return rt


Rt = Annotated[Runtime, Depends(runtime)]


async def db_session(rt: Rt) -> AsyncIterator[AsyncSession]:
    async with rt.sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise


Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


@dataclass(slots=True)
class Caller:
    kind: str
    sub: str
    client_id: str
    product: str | None
    scopes: frozenset[str]
    claims: dict[str, Any] = field(repr=False)
    user: User | None = None

    @property
    def actor(self) -> dict[str, str]:
        if self.kind == "agent":
            return {
                "type": "agent",
                "id": str(self.claims.get("agent_id")),
                "on_behalf_of": self.sub,
            }
        return {"type": self.kind, "id": self.sub}

    @property
    def me(self) -> User:
        if self.user is None:
            raise ProblemError(403, "forbidden", "this endpoint needs a user token")
        return self.user

    @property
    def product_or_core(self) -> str:
        return self.product or "core"


async def caller(request: Request, rt: Rt, session: Db) -> Caller:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ProblemError(401, "unauthenticated", "a bearer token is required")
    try:
        claims = await rt.keys.verify(header[7:].strip(), audience="resana")
    except jwt.PyJWTError as exc:
        raise ProblemError(401, "invalid_token", "the access token is invalid or expired") from exc
    kind = str(claims.get("resana_actor") or "user")
    client_id = str(claims.get("client_id") or claims.get("azp") or "")
    scopes = frozenset(str(claims.get("scope") or "").split())
    if claims.get("token_type") == "service" or kind == "service":
        _check_scopes(request, scopes)
        return Caller(
            "service", str(claims["sub"]), client_id, claims.get("product"), scopes, claims
        )
    user = await session.get(User, str(claims["sub"]))
    if user is None or user.disabled_at is not None:
        raise ProblemError(401, "invalid_token", "the account is not available")
    _check_scopes(request, scopes)
    client = await session.get(OAuthClient, client_id) if client_id else None
    return Caller(
        kind, user.id, client_id, client.product if client else None, scopes, claims, user
    )


def _check_scopes(request: Request, scopes: frozenset[str]) -> None:
    """403 ``insufficient_scope`` unless the token holds every scope the Platform API route needs
    (:mod:`resana_core.scopes`); a route the table does not name is refused."""
    route = request.scope.get("route")
    path = str(getattr(route, "path", "") or "")
    if not path.startswith(core_scopes.PREFIX):
        return
    needed = core_scopes.required(request.method, path)
    if needed is None:
        raise ProblemError(403, "insufficient_scope", "this route declares no scope")
    if core_scopes.missing(needed, scopes):
        raise insufficient_scope(needed)


Authed = Annotated[Caller, Depends(caller)]
OrgHeader = Annotated[str | None, Header(alias="X-Resana-Org")]


def org_hint(request: Request) -> str | None:
    """The org a call is about: ``X-Resana-Org`` (Kadr, Ahanroba, Pazira), else the ``org_id``
    (Fori, Moaref) or ``tenant`` (Niroo) query parameter. Bodies may also carry one; routes pass
    that to :func:`org_scope` first."""
    return (
        request.headers.get("x-resana-org")
        or request.query_params.get("org_id")
        or request.query_params.get("tenant")
        or None
    )


OrgHint = Annotated[str | None, Depends(org_hint)]
IdemHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


async def require_service(who: Authed) -> Caller:
    if who.kind != "service" or not who.product:
        raise ProblemError(403, "forbidden", "this endpoint is for product services")
    return who


async def require_user(who: Authed) -> Caller:
    if who.user is None:
        raise ProblemError(403, "forbidden", "this endpoint needs a user token")
    return who


ServiceCaller = Annotated[Caller, Depends(require_service)]
UserCaller = Annotated[Caller, Depends(require_user)]


async def org_scope(
    session: AsyncSession, who: Caller, org_id: str | None, *, closed_ok: bool = False
) -> str:
    """The org a call acts on; 404 when it does not exist, the caller is not a member, or it is
    closed (unless ``closed_ok``: the route then refuses what a closed org may not do). A service
    token acts only in an org that installed its product: 403 ``org_not_installed`` otherwise."""
    if not org_id:
        raise ProblemError(
            400, "org_required", "name the organization (X-Resana-Org header or org_id)"
        )
    org = await session.get(Org, org_id)
    if org is None or (org.deleted_at is not None and not closed_ok):
        raise ProblemError(404, "not_found", "organization not found")
    if who.user is not None:
        member = await session.scalar(
            select(Membership.role).where(
                Membership.org_id == org_id, Membership.user_id == who.user.id
            )
        )
        if member is None:
            raise ProblemError(404, "not_found", "organization not found")
    elif not who.product or not await installs.installed(session, org_id, who.product):
        raise ProblemError(
            403,
            "org_not_installed",
            f"{who.product or 'this client'} is not installed for this organization",
            org_id=org_id,
            product=who.product,
        )
    return org_id


async def load_owned[T](
    session: AsyncSession,
    model: type[T],
    ident: Any,
    who: Caller,
    *,
    what: str,
    org: str | None = None,
    product_attr: str | None = "product",
    owner_attr: str | None = None,
    closed_ok: bool = False,
    lock: bool = False,
) -> T:
    """The row ``ident`` of ``model`` when the caller owns it; 404 otherwise, never 403, so ids
    cannot be probed.

    A row with an ``org_id`` must be in an org the caller may act in (a member's org; for a
    service token an org that installed its product, see :func:`org_scope`) and in ``org`` when
    the call names one. A service token must also be the row's product (``product_attr``) where
    rows belong to one product. A row without an org belongs to a person (``owner_attr``)."""
    row = await session.get(model, ident, with_for_update=lock)
    if row is None:
        raise not_found(what)
    row_org = getattr(row, "org_id", None)
    if org and row_org != org:
        raise not_found(what)
    if who.user is None and product_attr and getattr(row, product_attr) != who.product:
        raise not_found(what)
    if row_org is not None:
        try:
            await org_scope(session, who, row_org, closed_ok=closed_ok)
        except ProblemError as exc:
            raise not_found(what) from exc
    elif who.user is not None and (owner_attr is None or getattr(row, owner_attr) != who.user.id):
        raise not_found(what)
    return row


async def idempotent(
    session: AsyncSession,
    *,
    scope: str,
    key: str | None,
    status_code: int,
    compute: Callable[[], Awaitable[dict[str, Any]]],
) -> JSONResponse:
    if key:
        hit = await session.get(IdempotencyRecord, (scope, key))
        if hit is not None:
            return JSONResponse(
                hit.response, status_code=hit.status_code, headers={"Idempotent-Replayed": "true"}
            )
    body = await compute()
    if key:
        session.add(
            IdempotencyRecord(
                scope=scope,
                key=key,
                status_code=status_code,
                response=body,
                created_at=datetime.now(UTC),
            )
        )
    return JSONResponse(body, status_code=status_code)
