"""How a verified token becomes the caller (``principal_from_claims``). Verifying tokens against
Core's signing keys is tested with Core's own tokens in ``integration/test_tokens.py``."""

import pytest

from pazira_api.errors import Problem
from pazira_api.security import principal_from_claims


def test_delegated_organization_cannot_be_overridden() -> None:
    claims = {"sub": "usr_1", "act": {"sub": "resana-core"}, "org_id": "org_1"}
    assert principal_from_claims(claims, "t", None).org_id == "org_1"
    assert principal_from_claims(claims, "t", "org_1").org_id == "org_1"
    with pytest.raises(Problem) as mismatch:
        principal_from_claims(claims, "t", "org_2")
    assert mismatch.value.status == 403
    for malformed in ("", " ", 42, ["org_1"]):
        with pytest.raises(Problem) as invalid:
            principal_from_claims({**claims, "org_id": malformed}, "t", "org_2")
        assert invalid.value.status == 401
    assert principal_from_claims({"sub": "usr_1"}, "t", None).org_id is None
    assert principal_from_claims({"sub": "usr_1"}, "t", "org_2").org_id == "org_2"


def test_agent_tokens_are_recognised() -> None:
    principal = principal_from_claims(
        {"sub": "usr_1", "scope": ["x"], "act": {"sub": "agent:jooya"}}, "t", None
    )
    assert principal.agent == "agent:jooya"
    assert principal.is_agent


def test_people_are_not_agents() -> None:
    principal = principal_from_claims(
        {"sub": "usr_1", "scope": "a:read b:write", "name": "نگار"}, "secret-token-value", "org_1"
    )
    assert principal.scopes == {"a:read", "b:write"}
    assert principal.subject == "user:usr_1"
    assert not principal.is_agent
    assert "secret-token-value" not in repr(principal)


def test_a_call_cores_gateway_relays_names_the_agent_and_its_run() -> None:
    act = {"sub": "resana-core", "agent": "resana.copilot", "run": "run_1"}
    principal = principal_from_claims({"sub": "usr_1", "scope": [], "act": act}, "t", "org_1")
    assert (principal.agent, principal.run_id) == ("resana.copilot", "run_1")
