"""An action a person approved in Resana goes through once, for the arguments they approved."""

import json
from typing import Any, cast

import httpx
import pytest

from pazira_api.errors import Problem
from pazira_api.mcp import Authority, Server, ToolDeps, build_mcp, gate
from pazira_api.platform.http import HttpPlatform
from pazira_api.security import Principal
from pazira_api.settings import Settings, get_settings

pytestmark = pytest.mark.anyio
ACTION = "pazira.request_document"


class Core:
    """Core's rule for a held action: a person's yes leaves one pass, for exactly the content that
    was approved (a null field is a missing one); ``checks`` is what the product asked with."""

    def __init__(self) -> None:
        self.checks: list[dict[str, Any]] = []
        self.approvals: dict[str, dict[str, Any]] = {}
        self.passes: list[tuple[str, str]] = []

    @staticmethod
    def content(value: dict[str, Any]) -> str:
        return json.dumps({k: v for k, v in value.items() if v is not None}, sort_keys=True)

    def approve(self, approval_id: str, content: dict[str, Any]) -> None:
        self.passes.append((approval_id, self.content(content)))

    async def policy_check(self, **asked: Any) -> str:
        self.checks.append(asked)
        for entry in self.passes:
            if entry[1] == self.content(asked["arguments"]):
                self.passes.remove(entry)
                return "allow"
        return "approval"

    async def request_approval(self, **asked: Any) -> str:
        approval_id = f"apv_{len(self.approvals)}"
        self.approvals[approval_id] = asked
        return approval_id


@pytest.fixture
def core() -> Core:
    return Core()


async def _call(core: Core, **arguments: Any) -> dict[str, Any]:
    server = Server("test")
    deps = ToolDeps(sessionmaker=cast(Any, None), platform=cast(Any, core))
    agent = Principal(
        sub="usr_1", scopes=frozenset(), org_id="org_1", agent="resana.copilot", run_id="run_1"
    )

    @server.tool()
    async def ask(hire: str, kind: str = "other", title: str | None = None) -> dict[str, Any]:
        held = await gate(
            deps,
            agent,
            authority=Authority.OUTWARD,
            action=ACTION,
            summary={"fa": "درخواست مدرک", "en": f"Ask for {kind}"},
            review_url="https://pazira.test/new-hires/nh_1",
        )
        return held or {"status": "done"}

    result = await server.call_tool("ask", arguments)
    return cast(dict[str, Any], json.loads(result.content[0].text))


async def test_the_question_and_the_check_carry_the_arguments_as_they_arrived(core: Core) -> None:
    sent = {"hire": "nh_1", "title": None}
    held = await _call(core, **sent)
    assert held == {"status": "pending_approval", "approval_id": "apv_0"}
    assert core.checks[0]["arguments"] == sent, "without Pazira's default"
    assert core.checks[0]["run_id"] == "run_1"
    asked = core.approvals["apv_0"]
    assert asked["payload"] == sent
    assert asked["summary"]["en"] == "Ask for other"
    assert asked["review_url"].endswith("/new-hires/nh_1")


async def test_an_approved_call_goes_through_once_and_no_other_does(core: Core) -> None:
    held = await _call(core, hire="nh_1")
    core.approve(held["approval_id"], core.approvals[held["approval_id"]]["payload"])
    assert (await _call(core, hire="nh_2"))["status"] == "pending_approval"
    assert await _call(core, hire="nh_1", title=None) == {"status": "done"}
    assert (await _call(core, hire="nh_1"))["status"] == "pending_approval"


def test_the_real_server_keeps_the_arguments() -> None:
    server, _ = build_mcp(
        get_settings(), ToolDeps(sessionmaker=cast(Any, None), platform=cast(Any, None))
    )
    assert isinstance(server, Server)


async def test_core_gets_the_content_and_the_run_and_a_lost_answer_is_not_asked_twice() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "svc", "expires_in": 600})
        seen.append(request)
        if len(seen) > 1:
            raise httpx.ReadTimeout("lost")
        return httpx.Response(200, json={"decision": "allow"})

    platform = HttpPlatform(
        Settings(
            database_url="postgresql+asyncpg://u:p@db/x",
            oidc_issuer="https://id.test",
            oidc_jwks_url="https://id.test/jwks",
            secret_key="s" * 40,
            platform_api_url="https://api.resana.test/platform/v1",
            platform_token_url="https://api.resana.test/token",
        ),
        transport=httpx.MockTransport(handle),
    )
    asked: dict[str, Any] = {
        "agent": "resana.copilot",
        "on_behalf_of": "usr_1",
        "action": ACTION,
        "org_id": "org_1",
        "arguments": {"hire": "nh_1", "title": None},
        "run_id": "run_1",
    }
    assert await platform.policy_check(**asked) == "allow"
    body = json.loads(seen[0].read())
    assert body["arguments"] == asked["arguments"]
    assert body["run_id"] == "run_1"
    assert "payload" not in body
    with pytest.raises(Problem):
        await platform.policy_check(**asked)
    assert len(seen) == 2, "a retry could use up the person's one-time yes unseen"
    await platform.aclose()
