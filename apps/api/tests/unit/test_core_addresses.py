from collections.abc import Awaitable, Callable

import httpx
import pytest

from pazira_api.errors import Problem
from pazira_api.platform.http import HttpPlatform
from pazira_api.settings import Settings

pytestmark = pytest.mark.anyio
Call = Callable[[HttpPlatform, str], Awaitable[object]]
INVALID_IDS = ("", ".", "..", "a/../b", "a\\b", "%2f", "a?other", "a#fragment", "a" * 256)


def refused(req: httpx.Request) -> httpx.Response:
    pytest.fail(f"Unexpected outbound request to {req.url.path}")


def client(transport: httpx.MockTransport) -> HttpPlatform:
    return HttpPlatform(
        Settings(
            database_url="postgresql+asyncpg://u:p@db/x",
            oidc_issuer="https://id.test",
            oidc_jwks_url="https://id.test/jwks",
            secret_key="s" * 40,
            platform_api_url="https://core.test/platform/v1",
            platform_token_url="https://core.test/token",
        ),
        transport=transport,
    )


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda c, value: c.get_user("user:" + value), id="get_user"),
        pytest.param(lambda c, value: c.org_members(value), id="org_members"),
        pytest.param(lambda c, value: c.download_file(value), id="download_file"),
        pytest.param(lambda c, value: c.file_url(value), id="file_url"),
        pytest.param(lambda c, value: c.delete_file(value), id="delete_file"),
        pytest.param(lambda c, value: c.revoke_grant(value), id="revoke_grant"),
        pytest.param(
            lambda c, value: c.report_dsr_result(dsr_id=value, status="done"),
            id="report_dsr_result",
        ),
        pytest.param(
            lambda c, value: c.handoff_document(
                user_id="u", product=value, file_id="f", purpose="test"
            ),
            id="handoff_document",
        ),
        pytest.param(
            lambda c, value: c.register_prompt("prompts/pazira/" + value, {}), id="register_prompt"
        ),
        pytest.param(
            lambda c, value: c.calendar_action(org_id="org", action=value, body={}),
            id="calendar_action",
        ),
        pytest.param(
            lambda c, value: c.webhook_update(org_id="org", webhook_id=value, url=None, events=[]),
            id="webhook_update",
        ),
        pytest.param(
            lambda c, value: c.webhook_delete(org_id="org", webhook_id=value), id="webhook_delete"
        ),
        pytest.param(
            lambda c, value: c.webhook_test(org_id="org", webhook_id=value), id="webhook_test"
        ),
        pytest.param(
            lambda c, value: c.webhook_rotate_secret(org_id="org", webhook_id=value),
            id="webhook_rotate_secret",
        ),
        pytest.param(
            lambda c, value: c.webhook_deliveries(org_id="org", webhook_id=value),
            id="webhook_deliveries",
        ),
        pytest.param(
            lambda c, value: c.integration_call(
                org_id="org", provider=value, action="read", arguments={}
            ),
            id="integration_call",
        ),
        pytest.param(
            lambda c, value: c.integration_call(
                org_id="org", provider="calendar", action=value, arguments={}
            ),
            id="integration_call_second",
        ),
    ],
)
async def test_the_client_rejects_an_invalid_identifier_before_auth_or_http(call: Call) -> None:
    platform = client(httpx.MockTransport(refused))
    try:
        for value in INVALID_IDS:
            with pytest.raises(Problem) as error:
                await call(platform, value)
            assert error.value.status == 404
    finally:
        await platform.aclose()


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda c, value: c.verify_otp(otp_id=value, code="123456"), id="verify_otp"),
        pytest.param(
            lambda c, value: c.fetch_hire(product=value, ref_id="hire", org_id="org"),
            id="fetch_hire",
        ),
        pytest.param(
            lambda c, value: c.fetch_hire(product="kadr", ref_id=value, org_id="org"),
            id="fetch_hire_second",
        ),
    ],
)
async def test_optional_lookups_return_no_result_before_auth_or_http(call: Call) -> None:
    platform = client(httpx.MockTransport(refused))
    try:
        for value in INVALID_IDS:
            assert await call(platform, value) is None
    finally:
        await platform.aclose()


async def test_prompt_registry_preserves_only_the_products_own_namespace() -> None:
    seen: list[str] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "local", "expires_in": 600})
        return httpx.Response(200, json={"version": 1})

    platform = client(httpx.MockTransport(record))
    try:
        for prompt in ("prompts/other/title", "title", "prompts/pazira/team/title"):
            with pytest.raises(Problem):
                await platform.register_prompt(prompt, {})
        assert not seen
        await platform.register_prompt("prompts/pazira/title_v1", {})
        assert seen == ["/token", "/platform/v1/ai/prompts/prompts/pazira/title_v1"]
    finally:
        await platform.aclose()
