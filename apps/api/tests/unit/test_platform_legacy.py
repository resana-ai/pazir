"""What Pazira asks of the previous Core only (``PAZIRA_LEGACY_MAILBOX``, legacy hire events).

Resana Core v2 has neither route, so there is no Core to run these against: the answers below are
the previous Core's, played by an ``httpx`` mock transport. Everything that talks to Core v2 is
tested against Core v2 (tests/integration).
"""

import json
from typing import Any

import httpx
import pytest

from pazira_api.errors import Problem
from pazira_api.platform.http import HttpPlatform
from pazira_api.settings import Settings

pytestmark = pytest.mark.anyio

CALL: dict[str, Any] = {
    "org_id": "org_1",
    "provider": "google",
    "action": "send_mail",
    "arguments": {"to": "a@example.org"},
}


def _platform(answer: Any) -> tuple[HttpPlatform, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "svc", "expires_in": 600})
        seen.append(request)
        if isinstance(answer, Exception):
            raise answer
        response: httpx.Response = answer(request) if callable(answer) else answer
        return response

    settings = Settings(
        database_url="postgresql+asyncpg://u:p@db/x",
        oidc_issuer="https://id.test",
        oidc_jwks_url="https://id.test/jwks",
        secret_key="s" * 40,
        platform_api_url="https://api.resana.test/platform/v1",
        platform_token_url="https://api.resana.test/token",
    )
    return HttpPlatform(settings, transport=httpx.MockTransport(handle)), seen


async def test_a_connected_service_is_called_for_the_company_with_its_key() -> None:
    platform, seen = _platform(httpx.Response(200, json={"result": {"message_id": "msg_1"}}))
    result = await platform.integration_call(**CALL, idempotency_key="welcome:nh_1")
    assert result == {"message_id": "msg_1"}
    sent = seen[-1]
    assert sent.url.path == "/platform/v1/integrations/providers/google/actions/send_mail"
    assert sent.headers["authorization"] == "Bearer svc"
    assert sent.headers["x-resana-org"] == "org_1"
    assert sent.headers["idempotency-key"] == "welcome:nh_1"
    assert json.loads(sent.read()) == {"arguments": {"to": "a@example.org"}}
    await platform.aclose()


@pytest.mark.parametrize("status", [404, 409])
async def test_no_connection_is_not_an_error(status: int) -> None:
    platform, _ = _platform(httpx.Response(status, json={"code": "CORE_NO_CONNECTION"}))
    assert await platform.integration_call(**CALL) is None
    await platform.aclose()


@pytest.mark.parametrize(
    "answer", [httpx.Response(422), httpx.Response(503), httpx.ConnectError("x")]
)
async def test_a_refusal_or_an_outage_is_upstream_unavailable(answer: Any) -> None:
    platform, _ = _platform(answer)
    with pytest.raises(Problem) as refused:
        await platform.integration_call(**CALL)
    assert refused.value.slug == "upstream-unavailable"
    await platform.aclose()


async def test_the_previous_cores_hire_has_its_own_names_for_two_fields() -> None:
    platform, _ = _platform(
        httpx.Response(
            200,
            json={"name": "نیلوفر رضایی", "phone": "+989121234567", "role_title": "حسابدار"},
        )
    )
    hire = await platform.fetch_hire(product="kadr", ref_id="app_1", org_id="org_1")
    assert hire is not None
    assert hire["mobile"] == "+989121234567"
    assert hire["position_title"] == "حسابدار"
    await platform.aclose()
