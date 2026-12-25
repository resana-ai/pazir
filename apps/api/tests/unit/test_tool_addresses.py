"""A value in the address of a route can never lead a tool or a client to another route."""

import re
from pathlib import Path

import pytest

from pazira_api.mcp import ToolError
from pazira_api.mcp.actions import PATH_PART, Action, fill
from pazira_api.mcp.catalog import ACTIONS
from pazira_api.platform.paths import segment

ROOT = Path(__file__).parents[4]
WRONG = (
    "", ".", "..", "../", "x/../../other", "%2e%2e%2f", "%2e%2e", "a/b", "a\\b",
    "a?b", "a#b", "a;b", "a b", " a", "a\n", "a\x00", "{x}", "پنهان",
)  # fmt: skip
CLIENTS = ("apps/api/src/pazira_api/platform/http.py",)
UNCHECKED = re.compile(
    r'f"/[^"?{]*(?:\{_?seg(?:ment)?\([^"?{]*)*\{(?!_?seg|AD_POLISH_ID|path)[^"]*"'
)


def templates(action: Action) -> tuple[list[str], list[str]]:
    routes = action.route if isinstance(action.route, dict) else {"": action.route}
    others = [getattr(action, name, "") for name in ("update", "current", "check", "page")]
    return list(routes.values()), [path for path in others if path]


@pytest.mark.parametrize("action", ACTIONS.values(), ids=lambda a: a.name)
def test_a_value_that_changes_an_address_is_refused_by_name(action: Action) -> None:
    routes, others = templates(action)
    for path in (*routes, *others):
        names = PATH_PART.findall(path)
        for name in names:
            for value in WRONG:
                with pytest.raises(ToolError) as told:
                    fill(path, {**dict.fromkeys(names, "rec_1"), name: value})
                assert name in str(told.value), (path, value)


@pytest.mark.parametrize("value", WRONG)
def test_no_client_takes_an_address_for_an_id(value: str) -> None:
    assert segment(value) is None


@pytest.mark.parametrize("value", ["org_06HASH4W45SBH38031QXPJZ01M", "a.b", "2026-10-03", "_x-1"])
def test_a_real_id_stays_what_it_is(value: str) -> None:
    assert segment(value) == value


@pytest.mark.parametrize("name", CLIENTS)
def test_every_address_of_a_client_is_checked(name: str) -> None:
    source = (ROOT / name).read_text("utf-8")
    assert UNCHECKED.findall(source) == []
    assert UNCHECKED.findall('f"/files/{seg(file_id)}/{name}"')
