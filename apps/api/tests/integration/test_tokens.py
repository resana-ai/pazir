"""Pazira verifies the access tokens Core issues (Core's signing keys, issuer, ``pazira``
audience) and refuses the rest: another product's token, a tampered one, a forged one."""

import base64
import json
import time
from collections.abc import Callable
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI

from pazira_api.errors import Problem
from pazira_api.security import decode_token, principal_from_claims
from pazira_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_core_tokens_are_verified(
    app: FastAPI, people: Any, as_user: Callable[..., Any]
) -> None:
    hr = as_user("usr_hr", scopes=frozenset({"pazira.new_hires:read"}))
    claims = await decode_token(hr.token)
    principal = principal_from_claims(claims, hr.token, people.org("org_test"))
    assert principal.sub == people.uid("usr_hr")
    assert "pazira.new_hires:read" in principal.scopes
    assert not principal.is_agent
    agent = as_user("usr_admin", scopes=frozenset({"pazira.new_hires:read"}), agent=True)
    acting = principal_from_claims(await decode_token(agent.token), agent.token, None)
    assert acting.sub == people.uid("usr_admin")
    assert acting.is_agent


def _tampered(token: str) -> str:
    """The same token with one more scope written into its payload (the signature no longer
    matches)."""
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["scope"] = f"{claims.get('scope', '')} pazira.ops:write"
    raw = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"{header}.{raw}.{signature}"


def _forged() -> str:
    """A token signed with someone else's key, claiming Core as its issuer."""
    now = int(time.time())
    claims = {
        "sub": "usr_forged",
        "iss": str(get_settings().oidc_issuer).rstrip("/"),
        "aud": "pazira",
        "iat": now,
        "exp": now + 300,
        "scope": "pazira.ops:write",
    }
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "forged"})


@pytest.mark.parametrize("case", ["another_product", "tampered", "forged"])
async def test_other_tokens_are_refused(
    app: FastAPI, people: Any, as_user: Callable[..., Any], case: str
) -> None:
    token = {
        # Fori's own service token: issued by Core, but not for Pazira
        "another_product": lambda: people.core.service_token("fori-api", "core.hires:write"),
        "tampered": lambda: _tampered(as_user("usr_hr").token),
        "forged": _forged,
    }[case]()
    with pytest.raises(Problem) as refused:
        await decode_token(token)
    assert refused.value.status == 401
    assert refused.value.slug == "invalid-token"
