"""Builds valid arguments for a tool from its own input schema, so that one test can call every
tool of the manifest. ``values`` gives ids and the few texts a schema cannot describe, by name."""

import json
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from pazira_api.mcp import actions
from pazira_api.mcp.once import Once

Schema = Mapping[str, Any]
REFUSED = (404, 405, 422)
REFUSED_WORDS = ("not-found", "validation-error", "method-not-allowed")


class NoValueError(Exception):
    pass


def _resolved(schema: Schema, root: Schema) -> Schema:
    while "$ref" in schema:
        found: Any = root
        for part in schema["$ref"].removeprefix("#/").split("/"):
            found = found[part]
        schema = {**found, **{k: v for k, v in schema.items() if k != "$ref"}}
    options = schema.get("anyOf") or schema.get("oneOf") or schema.get("allOf")
    if options and "type" not in schema:
        real = [o for o in options if _resolved(o, root).get("type") != "null"]
        rest = {k: v for k, v in schema.items() if k not in ("anyOf", "oneOf", "allOf")}
        return {**_resolved(real[0], root), **rest}
    return schema


def _text(name: str, schema: Schema) -> str:
    soon = datetime.now(UTC) + timedelta(days=3)
    made = {
        "date-time": soon.replace(microsecond=0).isoformat(),
        "date": (datetime.now(UTC).date() + timedelta(days=10)).isoformat(),
        "time": "09:00:00",
        "email": "every.tool@example.com",
        "uri": "https://example.com/page",
    }.get(str(schema.get("format")))
    if made:
        return made
    if name.endswith("_id") or schema.get("pattern"):
        raise NoValueError(name)
    text = "A plain sentence for this test".ljust(int(schema.get("minLength", 0)), ".")
    return text[: schema.get("maxLength", 200)]


def example(schema: Schema, root: Schema, name: str, values: Mapping[str, Any]) -> Any:
    if name in values:
        return values[name]
    schema = _resolved(schema, root)
    if "const" in schema:
        return schema["const"]
    if schema.get("enum"):
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object":
        known = schema.get("properties", {})
        return {n: example(known[n], root, n, values) for n in schema.get("required", [])}
    if kind == "array":
        one = name.removesuffix("s")
        return [example(schema.get("items", {}), root, one, values)]
    if kind in ("integer", "number"):
        return max(1, schema.get("minimum", 1))
    if kind == "boolean":
        return True
    if kind == "string":
        return _text(name, schema)
    raise NoValueError(name)


def choices(tool: Schema) -> tuple[str, list[str]]:
    for name, schema in tool["inputSchema"].get("properties", {}).items():
        listed = str(schema.get("description", ""))
        if listed.startswith("one of: "):
            return name, listed.removeprefix("one of: ").split(", ")
    return "", [""]


def arguments(tool: Schema, values: Mapping[str, Any], given: Mapping[str, Any]) -> dict[str, Any]:
    schema = tool["inputSchema"]
    known = schema.get("properties", {})
    unknown = set(given) - set(known)
    if unknown:
        raise NoValueError(f"{', '.join(sorted(unknown))} is not an argument")
    needed = [n for n in schema.get("required", []) if n not in given]
    return {**{n: example(known[n], schema, n, values) for n in needed}, **given}


def refused(answer: Mapping[str, Any]) -> Any:
    error = answer.get("error")
    if not error:
        return None
    status = answer.get("status")
    if isinstance(error, Mapping):
        status = error.get("status")
        error = f"{error.get('type')}: {error.get('detail')} {error.get('errors', '')}"
    wrong = status in REFUSED or any(word in str(error) for word in REFUSED_WORDS)
    return f"{error} {answer.get('detail', '')}".strip() if wrong else None


class Repeats:
    """The same call with the same Idempotency-Key must not run the tool a second time."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.ran = 0
        real = Once._run

        async def counted(*given: Any) -> Any:
            self.ran += 1
            return await real(*given)

        monkeypatch.setattr(Once, "_run", counted)

    async def __call__(self, ask: Callable[[], Awaitable[Any]], first: Any) -> str | None:
        """What went wrong, or None; a call that did nothing may run again."""
        said = first.get("structuredContent", first)
        waits = said.get("status") == "pending_approval"
        if first.get("isError") or said.get("error") or waits:
            return None
        before = self.ran
        again = await ask()
        if self.ran != before:
            return "ran again for the same key"
        return None if again == first else f"another answer for the same key: {again}"[:400]


class Addresses:
    """A value that would change an address is refused before any card or route."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.routes = 0
        real = actions.request

        async def counted(*given: Any, **named: Any) -> Any:
            self.routes += 1
            return await real(*given, **named)

        monkeypatch.setattr(actions, "request", counted)

    async def __call__(
        self, action: Any, option: str, given: Mapping[str, Any], ask: Callable[..., Awaitable[Any]]
    ) -> str | None:
        if action is None:
            return None
        route = action.route[option] if isinstance(action.route, dict) else action.route
        for name in actions.PATH_PART.findall(route):
            before = self.routes
            try:
                said = str(await ask(**{**given, name: "x/../../other"}))
            except json.JSONDecodeError as plain:
                said = plain.doc
            if self.routes != before:
                return f"{name} reached a route"
            # MCP can reject the schema before the endpoint performs its field check.
            if (
                "validation-error" not in said and "validation error" not in said
            ) or name not in said:
                return f"{name} was not refused: {said[:200]}"
        return None
