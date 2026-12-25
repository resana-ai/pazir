"""Pazira's manifest declares every MCP tool the server offers, with the class the server enforces.

Core classes a tool by the manifest (``read``, ``write``, ``outward``, ``critical``): an outward
tool waits for approval or the person's autonomy cap and a critical one for a person. A tool the
manifest does not name would be classed by its annotations, so the two lists are held together.
"""

from pathlib import Path

import yaml

from pazira_api.mcp.tools import CATALOG

REPO = Path(__file__).resolve().parents[4]
MANIFEST = yaml.safe_load((REPO / "deploy" / "resana" / "product.yaml").read_text(encoding="utf-8"))


def test_every_tool_is_declared_with_the_class_the_server_enforces() -> None:
    declared = MANIFEST["tools"]
    wrong = {
        name: (declared.get(name), authority.value)
        for name, (authority, _) in CATALOG.items()
        if declared.get(name) != authority.value
    }
    assert not wrong, f"manifest class vs server class: {wrong}"


def test_the_manifest_matches_the_installed_tool_catalog() -> None:
    assert set(MANIFEST["tools"]) == set(CATALOG)


def test_every_scope_a_tool_needs_is_a_declared_agent_scope() -> None:
    agent = {s["name"] for s in MANIFEST["scopes"] if s.get("agent")}
    needed = {scope for _, scope in CATALOG.values()}
    assert needed <= agent, f"agents cannot ask for {sorted(needed - agent)}"
