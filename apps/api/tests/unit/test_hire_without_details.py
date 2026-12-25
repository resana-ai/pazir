"""A hire Core cannot share (no agreement, or no mobile) is told to people ops, not dropped."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from pazira_api.events import handlers
from pazira_api.services import new_hires

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize(
    ("record", "reason"), [(None, "consent"), ({"name": "نیلوفر", "mobile": ""}, "mobile")]
)
async def test_people_ops_hear_of_a_hire_without_details(
    monkeypatch: pytest.MonkeyPatch, record: dict[str, Any] | None, reason: str
) -> None:
    told, create = AsyncMock(), AsyncMock()
    monkeypatch.setattr(handlers, "tenant_ctx", AsyncMock())
    monkeypatch.setattr(handlers, "_tell_people_ops", told)
    monkeypatch.setattr(new_hires, "create", create)
    session = SimpleNamespace(scalars=AsyncMock(return_value=Mock(first=Mock(return_value=None))))
    runtime = SimpleNamespace(
        platform=SimpleNamespace(fetch_hire=AsyncMock(return_value=record)),
        settings=SimpleNamespace(web_url="http://pazira.test/"),
    )
    event = {"data": {"org_id": "org_a", "product": "kadr", "ref_id": "app_1"}}
    await handlers.on_hire_recorded(session, runtime, event)  # type: ignore[arg-type]
    create.assert_not_awaited()
    assert told.await_args is not None
    assert told.await_args.kwargs["template"] == "hire_without_details"
    assert told.await_args.kwargs["data"]["reason"] == reason
