"""Gateway input checks run before approvals or delegated calls are prepared."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from resana_core.mcp import identifiers

SCHEMA = {
    "properties": {
        "contract_id": {"type": "string"},
        "task_ids": {"type": "array", "items": {"type": "string"}},
        "prompt_id": {"type": "string", "pattern": "^[a-z]+(/[a-z]+)*$"},
        "note": {"type": "string"},
        "rows": {
            "type": "array",
            "items": {"type": "object", "properties": {"record_id": {"type": "string"}}},
        },
    }
}


@pytest.mark.parametrize(
    "value", ["", ".", "..", "../", "%2e%2e%2f", "a/b", "a?b", "a#b", "x y", "a\\b", "a\n"]
)
def test_route_value_must_be_one_identifier(value: str) -> None:
    for args, field in (
        ({"contract_id": value}, "contract_id"),
        ({"task_ids": ["job_1", value]}, "task_ids"),
        ({"rows": [{"record_id": value}]}, "rows.record_id"),
    ):
        assert identifiers.strange(SCHEMA, args).startswith(field + ":")
    assert identifiers.strange(SCHEMA, {"note": value}) == ""


def test_references_text_and_product_namespaces_remain_usable() -> None:
    for item in ("job_123", "scope:abc", "شیراز", "a.b", "2026-12-27"):
        assert identifiers.strange(SCHEMA, {"contract_id": item, "task_ids": [item]}) == ""
    assert identifiers.strange(SCHEMA, {"prompt_id": "hire/offer"}) == ""
    assert identifiers.strange(SCHEMA, {"prompt_id": "../offer"}).startswith("prompt_id:")
    assert identifiers.strange(SCHEMA, {"task_ids": None}) == ""


@pytest.mark.anyio
@pytest.mark.parametrize("edited", [False, True])
async def test_refuse_before_approval_or_token_issuance(edited: bool) -> None:
    # Initialize service imports in the same order as the deployed application.
    from resana_core import main
    from resana_core.mcp.gateway import Gateway, Outcome, Principal, ToolSpec

    assert callable(main.create_app)
    spec = ToolSpec("pazira.review", "pazira", "review", "Review", SCHEMA, {}, "critical")
    principal = Principal("usr_test", "org_test", "assistant", "client_test")
    bad = {"contract_id": "a/b"}
    correct = {"contract_id": "contract_test"}
    earlier = SimpleNamespace(status="decided_approved")
    approved = SimpleNamespace(payload=correct, edited_payload=bad)
    gateway: Any = SimpleNamespace(
        rt=SimpleNamespace(settings=SimpleNamespace()),
        _approved_direct=AsyncMock(return_value=(approved, earlier)),
        _earlier=AsyncMock(return_value=None),
        _token=AsyncMock(),
    )
    result = await Gateway._prepare(
        gateway, AsyncMock(), principal, spec, correct if edited else bad, None, 0, None
    )
    assert isinstance(result, Outcome)
    assert result.status == "error"
    assert "contract_id" in (result.message or "")
    assert earlier.status == "decided_approved"
    gateway._token.assert_not_awaited()
    if not edited:
        gateway._approved_direct.assert_not_awaited()
