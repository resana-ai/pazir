"""Core uses the manifest's exact URL and a delegated bearer, without redirects."""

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
