"""Pazira's manifest asks Core for the scopes Pazira's calls need, and only those.

Core checks a scope on every Platform API route (``resana_core/scopes.py`` in the vendored Core,
403 ``insufficient_scope`` without it, and a route missing from the table is refused). Pazira calls
Core with its ``pazira-api`` service token, which asks for ``platform``: every core scope the
client lists in ``deploy/resana/product.yaml``. These tests read each call in ``HttpPlatform``,
look its route up in Core's own table and hold the manifest to it.
"""

import ast
import importlib.util
import re
from functools import cache
from pathlib import Path
from types import ModuleType

import yaml

REPO = Path(__file__).resolve().parents[4]
HTTP_PLATFORM = REPO / "apps" / "api" / "src" / "pazira_api" / "platform" / "http.py"
MANIFEST = REPO / "deploy" / "resana" / "product.yaml"
CORE_SCOPES = REPO / "platform" / "core" / "src" / "resana_core" / "scopes.py"


@cache
def core_scopes() -> ModuleType:
    """Core's scope table, loaded from the vendored source (it needs nothing but the stdlib)."""
    spec = importlib.util.spec_from_file_location("vendored_core_scopes", CORE_SCOPES)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _template(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(part.value) if isinstance(part, ast.Constant) else "{}" for part in node.values
        )
    return None


def pazira_calls() -> list[tuple[str, str]]:
    """Every ``self._call(method, path, ...)`` in ``HttpPlatform``: (method, path with ``{}``)."""
    calls: list[tuple[str, str]] = []
    for node in ast.walk(ast.parse(HTTP_PLATFORM.read_text(encoding="utf-8"))):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "_call"
        ):
            method, path = node.args[0], node.args[1]
            assert isinstance(method, ast.Constant), f"line {node.lineno}: a literal method"
            template = _template(path)
            assert template is not None, f"line {node.lineno}: a literal or f-string path"
            calls.append((str(method.value), template))
    return calls


def route_of(method: str, path: str) -> tuple[str, tuple[str, ...]] | None:
    """The route of Core's table that serves ``path``, and its scopes: the most literal match."""
    scopes = core_scopes()
    probe = path.split("?")[0].replace("{}", "x")
    matches = []
    for (table_method, route), needed in scopes.ROUTE_SCOPES.items():
        pattern = re.sub(r"\{\w+:path\}", ".+", route.removeprefix(scopes.PREFIX))
        pattern = re.sub(r"\{\w+\}", "[^/]+", pattern)
        if table_method == method and re.fullmatch(pattern, probe):
            matches.append((route, needed))
    return min(matches, key=lambda m: m[0].count("{")) if matches else None


def client_scopes(client_id: str) -> list[str]:
    manifest = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    (client,) = [c for c in manifest["oidc_clients"] if c["client_id"] == client_id]
    return [str(s) for s in client["scopes"]]


def test_every_platform_call_is_a_route_core_knows() -> None:
    calls = pazira_calls()
    assert len(calls) > 30
    unknown = [call for call in calls if route_of(*call) is None]
    assert not unknown, f"Core refuses routes missing from its table: {unknown}"


def test_pazira_api_holds_the_scope_of_every_call() -> None:
    scopes = core_scopes()
    held = scopes.held(scopes.defaults(client_scopes("pazira-api")))
    short = {
        f"{method} {path}": route[1]
        for method, path in pazira_calls()
        if (route := route_of(method, path)) and not set(route[1]) <= held
    }
    assert not short, f"pazira-api would get 403 insufficient_scope: {short}"


def test_pazira_api_lists_no_core_scope_it_does_not_use() -> None:
    scopes = core_scopes()
    needed = {s for call in pazira_calls() if (route := route_of(*call)) for s in route[1]}
    listed = scopes.listed(client_scopes("pazira-api"))
    unused = [s for s in listed if not scopes.implied(s) & needed]
    assert not unused, f"listed but never called: {unused}"
    # a :write where a :read does is also more than Pazira needs
    broader = [
        s
        for s in listed
        if s.endswith(":write") and s not in needed and s.replace(":write", ":read") in needed
    ]
    assert not broader, f"a :read is enough for {broader}"


def test_hires_are_read_never_written() -> None:
    """Pazira reads the hires Kadr, Fori and Niroo record in Core; it records none itself."""
    listed = core_scopes().listed(client_scopes("pazira-api"))
    assert "core.hires:read" in listed
    assert "core.hires:write" not in listed


def test_people_get_no_staff_scope_by_default_and_the_portal_only_its_own() -> None:
    scopes = core_scopes()
    console = client_scopes("pazira")
    assert "core.admin" in scopes.listed(console)
    assert "core.admin" not in scopes.defaults(console)
    # a new hire's token: their own account in Core, their own onboarding in Pazira
    portal = client_scopes("pazira-portal")
    assert scopes.listed(portal) == ["core.me:write"]
    assert {s for s in portal if s.startswith("pazira.")} == {
        "pazira.portal:read",
        "pazira.portal:write",
    }
