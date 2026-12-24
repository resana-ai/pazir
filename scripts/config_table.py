"""Generate the developer guide configuration table from the API Settings class.

uv run python scripts/config_table.py --write   # update DEVELOPMENT.md
uv run python scripts/config_table.py --check   # CI: fail if the tables are stale
"""

import argparse
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = next((ROOT / "apps").glob("*/src/*_api/settings.py"))
START, END = "<!-- config:start -->", "<!-- config:end -->"


def rows() -> list[tuple[str, str, str]]:
    source = SETTINGS.read_text().splitlines()
    tree = ast.parse("\n".join(source))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Settings")
    prefix = re.search(r'env_prefix="([A-Z_]+)"', SETTINGS.read_text())
    env_prefix = prefix.group(1) if prefix else ""
    out = []
    for node in cls.body:
        if not isinstance(node, ast.AnnAssign) or not isinstance(node.target, ast.Name):
            continue
        name = node.target.id
        line = source[node.lineno - 1]
        comment = line.split("#", 1)[1].strip() if "#" in line else ""
        above = node.lineno - 2
        while not comment and above >= 0 and source[above].strip().startswith("#"):
            comment = source[above].strip().lstrip("# ").strip()
            above -= 1
        default = "required" if node.value is None else ast.unparse(node.value)
        default = re.sub(r"^(AnyHttpUrl|SecretStr)\((.*)\)$", r"\2", default)
        out.append((f"`{env_prefix}{name.upper()}`", f"`{default}`", comment))
    return out


def table() -> str:
    lines = ["| Variable | Default | Meaning |", "|---|---|---|"]
    lines += [f"| {n} | {d} | {c.replace('|', '\\|')} |" for n, d, c in rows()]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    guide = ROOT / "DEVELOPMENT.md"
    text = guide.read_text()
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    updated = f"{head}{START}\n{table()}\n{END}{tail}"
    stale = updated != text
    if stale and args.write:
        guide.write_text(updated)
    if args.check and stale:
        print("Run make config-table to refresh the settings in DEVELOPMENT.md")
        return 1
    if not args.write and not args.check:
        print(table())
    return 0


if __name__ == "__main__":
    sys.exit(main())
