"""Every action of the pages has a tool or a written reason, and the lists are up to date."""

import asyncio
from pathlib import Path
from typing import Any, cast

import pytest

from pazira_api.main import create_app
from pazira_api.mcp import ToolError, build_mcp
from pazira_api.mcp.actions import fill, parameters, shown
from pazira_api.mcp.catalog import ACTIONS
from pazira_api.mcp.coverage import NO_TOOL, OTHER_TOOLS, covered, document
from pazira_api.mcp.rows import Rows
from pazira_api.mcp.tools import CATALOG
from pazira_api.settings import get_settings

ROOT = Path(__file__).resolve().parents[4]
PRIVATE = {"mobile", "email", "national_id", "iban", "address", "compensation", "variables"}


def test_every_action_of_the_pages_has_a_tool_or_a_reason() -> None:
    routes = {
        f"{method.upper()} {path}"
        for full, methods in create_app().openapi()["paths"].items()
        if full.startswith("/v1/")
        and not (path := full.removeprefix("/v1")).startswith(("/portal", "/ops"))
        for method in methods
    }
    tools, reasons = set(covered()), set(NO_TOOL)
    assert routes - tools - reasons == set()
    assert (tools | reasons) - routes == set()
    assert tools & reasons == set()
    assert set(OTHER_TOOLS.values()) <= set(CATALOG)


def test_the_table_is_up_to_date() -> None:
    server, _ = build_mcp(get_settings(), cast(Any, None))
    listed = {t.name: t.description or "" for t in asyncio.run(server.list_tools())}
    assert set(listed) == set(CATALOG)
    assert (ROOT / "docs" / "agent-actions.md").read_text("utf-8") == document(listed)


def test_an_outward_action_says_what_it_asks_and_no_action_shows_private_fields() -> None:
    for action in ACTIONS.values():
        assert not PRIVATE & set(action.keep), action.name
        assert (action.kind == "outward") == all(action.asks), action.name
        assert action.kind != "read" or action.keep, action.name
    assert not PRIVATE & set(parameters(ACTIONS["update_new_hire"]))


def test_an_id_cannot_change_the_address_and_answers_are_cleaned() -> None:
    for wrong in ("../offers", "..", "a/b", "a?x=1", "", None):
        with pytest.raises(ToolError):
            fill("/contracts/{contract_id}", {"contract_id": wrong})
    rows = {"mobile": "1", "text": "Call 09121112233", "items": [{"text": "x", "email": "y"}] * 30}
    view = Rows(21, 20)
    assert shown(rows, view, frozenset({"items"})) == {"items": [{}] * 10}
    assert view.told() == {"rows_shown": {"items": "21 to 30 of 30"}}
    view = Rows(None, 20)
    assert shown(rows, view, frozenset({"text", "items"})) == {
        "text": "Call [phone]",
        "items": [{"text": "x"}] * 20,
    }
    assert view.told()["rows_shown"] == {"items": "1 to 20 of 30"}
    assert "rows_from=21" in view.told()["more"]
