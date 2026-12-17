"""Sign in with Resana: OIDC bearer tokens, scopes, active organisation and product relations.

- Tokens are verified against Resana identity's JWKS (RS256/ES256, issuer, audience).
- ``X-Resana-Org`` selects the active organisation; membership and product relations
  (e.g. ``pazira_admin``) come from Core's authorisation (OpenFGA) via the Platform API, briefly
  cached.
- Agent tokens carry an ``act`` claim (RFC 8693); "human-only" actions reject them with 403.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import cache
from typing import Annotated, Any

import anyio
import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from pazira_api.errors import Problem
from pazira_api.platform import Platform, get_platform
from pazira_api.settings import get_settings

bearer = HTTPBearer(auto_error=False, description="Access token from Sign in with Resana")


@dataclass(frozen=True, slots=True)
class Principal:
    sub: str
    scopes: frozenset[str]
    org_id: str | None
    token: str = field(repr=False, default="")
    name: str | None = None
    agent: str | None = None  # set when an agent acts on behalf of `sub`
    run_id: str | None = None  # the agent run Core's gateway acts for, if any

    @property
    def is_agent(self) -> bool:
        return self.agent is not None

    @property
    def subject(self) -> str:
        return f"user:{self.sub}"


@cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(str(get_settings().oidc_jwks_url), cache_keys=True, lifespan=300)


async def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        key = await anyio.to_thread.run_sync(_jwks().get_signing_key_from_jwt, token)
        claims: dict[str, Any] = jwt.decode(
            token,
            key.key,
            algorithms=["RS256", "ES256"],
            audience=settings.oidc_audience,
            issuer=str(settings.oidc_issuer).rstrip("/"),
            options={"require": ["exp", "iat", "sub"]},
        )
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise Problem(401, "invalid-token", "Invalid or expired token") from exc
    return claims


def principal_from_claims(claims: dict[str, Any], token: str, org_id: str | None) -> Principal:
    # Core's delegated tokens carry the active organization in the signed claims.
    # A caller may repeat that selection, never override it.
    bound = claims.get("org_id")
    if bound is not None:
        if not isinstance(bound, str) or not bound or bound.strip() != bound:
            raise Problem(401, "invalid-token", "Invalid organization claim")
        if org_id is not None and org_id != bound:
            raise Problem(403, "forbidden", "Token belongs to a different organization")
        org_id = bound
    scope = claims.get("scope", "")
    scopes = frozenset(scope.split() if isinstance(scope, str) else scope)
    act = claims.get("act")
    act = act if isinstance(act, dict) else {}
    # Core's gateway is the token's actor (``act.sub``) and names the agent beside it; a person's
    # yes is kept under the agent's name
    agent = act.get("agent") or act.get("sub")
    return Principal(
        sub=str(claims["sub"]),
        scopes=scopes,
        org_id=org_id,
        token=token,
        name=claims.get("name"),
        agent=str(agent) if agent else None,
        run_id=str(act["run"]) if act.get("run") else None,
    )


async def current_principal(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    x_resana_org: Annotated[
        str | None, Header(description="Active organisation id (org_…)")
    ] = None,
) -> Principal:
    if creds is None:
        raise Problem(401, "unauthenticated", "Authentication required")
    claims = await decode_token(creds.credentials)
    return principal_from_claims(claims, creds.credentials, x_resana_org)


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


def require_scope(scope: str) -> Callable[..., Awaitable[Principal]]:
    async def dependency(principal: CurrentPrincipal) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        return principal

    return dependency


async def ensure_relation(platform: Platform, principal: Principal, *relations: str) -> str:
    """Return the first relation the principal holds on its active org, or raise 403."""
    if principal.org_id is None:
        raise Problem(400, "org-required", "Organization header required")
    for relation in relations:
        if await platform.authz_check(
            subject=principal.subject, relation=relation, object=f"org:{principal.org_id}"
        ):
            return relation
    raise Problem(403, "forbidden", "Not allowed", required_relation=list(relations))


def require(
    scope: str, *relations: str, human_only: bool = False
) -> Callable[..., Awaitable[Principal]]:
    """Scope + org membership/relation (+ optionally "a person, not an agent") in one dependency.

    ``require("pazira.things:write", "pazira_admin", "admin")`` passes if the token has the
    scope and the user holds any of the relations on the ``X-Resana-Org`` organisation
    (default: ``member``).
    """

    async def dependency(
        request: Request,
        principal: CurrentPrincipal,
        platform: Annotated[Platform, Depends(get_platform)],
    ) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if human_only and principal.is_agent:
            raise Problem(403, "human-only", "Only a person can do this")
        relation = await ensure_relation(platform, principal, *(relations or ("member",)))
        request.state.relation = relation
        return principal

    return dependency
