"""Core uses the manifest's exact URL and a delegated bearer, without redirects."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from pazira_api.main import create_app
from pazira_api.settings import get_settings

HEADERS = {
    "Authorization": "Bearer synthetic",
    "Accept": "application/json, text/event-stream",
    "MCP-Protocol-Version": "2025-06-18",
}
REQUEST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}


@pytest.mark.anyio
async def test_shutdown_finishes_only_the_current_prompt_before_closing() -> None:
    started = asyncio.Event()
    replied = asyncio.Event()
    order: list[str] = []

    async def prompt(*_args: object) -> None:
        started.set()
        await replied.wait()
        order.append("response consumed")

    core = AsyncMock()
    core.register_prompt.side_effect = prompt
    core.aclose.side_effect = lambda: order.append("client closed")
    app = create_app(core)
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(started.wait(), timeout=3)
        asyncio.get_running_loop().call_soon(replied.set)
    assert order == ["response consumed", "client closed"]
    core.register_prompt.assert_awaited_once()


@pytest.mark.anyio
async def test_registration_drains_before_closing_its_http_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = asyncio.Event()
    order: list[str] = []

    async def pending(_platform: object, *, shutdown: asyncio.Event) -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            assert shutdown.is_set()
            order.append("registration drained")

    core = AsyncMock()
    core.aclose.side_effect = lambda: order.append("client closed")
    monkeypatch.setattr("pazira_api.main.REGISTRATION_GRACE_SECONDS", 0.02)
    monkeypatch.setattr("pazira_api.main.copilot.register_prompts_until_done", pending)
    app = create_app(core)
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(started.wait(), timeout=3)
    assert order == ["registration drained", "client closed"]


@pytest.mark.parametrize(
    ("server_root", "app_root", "prefix"),
    [("", "", ""), ("/api", "", "/api"), ("", "/api", ""), ("/api", "/api", "/api")],
)
def test_manifest_and_legacy_mcp_routes(
    monkeypatch: pytest.MonkeyPatch, server_root: str, app_root: str, prefix: str
) -> None:
    host = "pazira-api:8000"
    monkeypatch.setattr(get_settings(), "mcp_allowed_hosts", [host])
    monkeypatch.setattr("pazira_api.main.copilot.register_prompts_until_done", AsyncMock())
    app = create_app()
    app.root_path = app_root
    with TestClient(
        app, base_url=f"http://{host}", root_path=server_root, follow_redirects=False
    ) as client:
        for path in (f"{prefix}/mcp", f"{prefix}/mcp/"):
            response = client.post(path, headers=HEADERS, json=REQUEST)
            assert response.status_code == 200, response.text[:200]
            tools = {tool["name"] for tool in response.json()["result"]["tools"]}
            assert "get_first_week_plan" in tools
            wrong_host = client.post(
                path, headers={**HEADERS, "Host": "untrusted.test"}, json=REQUEST
            )
            assert wrong_host.status_code == 421
