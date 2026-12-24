"""Write docs/agent-actions.md and the tool list of deploy/resana/product.yaml."""

import asyncio
import os
import re
from pathlib import Path
from typing import Any, cast

from pazira_api.mcp import build_mcp
from pazira_api.mcp.coverage import document
from pazira_api.mcp.tools import CATALOG
from pazira_api.settings import get_settings

ROOT = Path(__file__).parents[1]


PLACEHOLDERS = {
    "PAZIRA_ENV": "test",
    "PAZIRA_DATABASE_URL": "postgresql+asyncpg://docs:docs@localhost:5432/docs",
    "PAZIRA_OIDC_ISSUER": "https://core.example.test",
    "PAZIRA_OIDC_JWKS_URL": "https://core.example.test/jwks",
    "PAZIRA_SECRET_KEY": "docs-only-not-a-secret-0000000000000000",
}


def described() -> dict[str, str]:
    server, _ = build_mcp(get_settings(), cast(Any, None))
    return {t.name: t.description or "" for t in asyncio.run(server.list_tools())}


def main() -> None:
    for name, value in PLACEHOLDERS.items():
        os.environ.setdefault(name, value)
    (ROOT / "docs" / "agent-actions.md").write_text(document(described()), encoding="utf-8")
    product = ROOT / "deploy" / "resana" / "product.yaml"
    rows = "".join(f"  {name}: {authority.value}\n" for name, (authority, _) in CATALOG.items())
    text = product.read_text(encoding="utf-8")
    product.write_text(re.sub(r"(?m)^tools:\n(?:  .*\n)+", f"tools:\n{rows}", text), "utf-8")


if __name__ == "__main__":
    main()
