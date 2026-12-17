"""Text PostgreSQL cannot store is refused at the edge with a 422 problem, before any handler.

PostgreSQL text and JSONB have no U+0000, and UTF-8 has no unpaired surrogates, yet a URL can carry
``%00`` and JSON can spell both as ``\\u`` escapes. Let through, they fail inside a query or an
INSERT as a 500. A JSON body is parsed here only to be checked: the route receives the same bytes.
"""

import json
from typing import Any
from urllib.parse import parse_qsl

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from pazira_api.errors import problem_response

MAX_ISSUES = 20
MESSAGES = {
    "null_character": "Text cannot contain the null character (U+0000)",
    "unpaired_surrogate": "Text cannot contain an unpaired surrogate (U+D800 to U+DFFF)",
}


def _unstorable(text: str) -> str | None:
    if "\x00" in text:
        return "null_character"
    try:
        text.encode("utf-8")  # json.loads joins valid pairs, so any surrogate left is unpaired
    except UnicodeEncodeError:
        return "unpaired_surrogate"
    return None


def _printable(text: str) -> str:
    """The text with its offending characters escaped, safe to send back in ``loc``."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8").replace("\x00", "\\u0000")


def _issue(loc: list[str | int], kind: str) -> dict[str, Any]:
    return {"loc": loc, "msg": MESSAGES[kind], "type": kind}


def url_issues(scope: Scope) -> list[dict[str, Any]]:
    issues = []
    if "\x00" in scope["path"]:  # the server has already percent-decoded the path
        issues.append(_issue(["path"], "null_character"))
    query = scope.get("query_string", b"").decode("latin-1")
    for name, value in parse_qsl(query, keep_blank_values=True):
        if kind := (_unstorable(name) or _unstorable(value)):
            issues.append(_issue(["query", _printable(name)], kind))
    return issues[:MAX_ISSUES]


def json_issues(document: Any) -> list[dict[str, Any]]:
    """Keys and strings of a parsed JSON document that cannot be stored, in document order."""
    issues: list[dict[str, Any]] = []
    pending: list[tuple[list[str | int], Any]] = [(["body"], document)]
    while pending and len(issues) < MAX_ISSUES:
        loc, value = pending.pop()
        if isinstance(value, str):
            if kind := _unstorable(value):
                issues.append(_issue(loc, kind))
        elif isinstance(value, dict):
            children: list[tuple[list[str | int], Any]] = []
            for key, item in value.items():
                if kind := _unstorable(key):
                    issues.append(_issue([*loc, _printable(key)], kind))
                children.append(([*loc, _printable(key)], item))
            pending.extend(reversed(children))
        elif isinstance(value, list):
            pending.extend(reversed([([*loc, i], item) for i, item in enumerate(value)]))
    return issues[:MAX_ISSUES]


def body_issues(body: bytes) -> list[dict[str, Any]]:
    try:
        document = json.loads(body)
    except ValueError, RecursionError:
        return []  # not JSON after all: the route answers that itself
    return json_issues(document)


def _is_json(scope: Scope) -> bool:
    """What FastAPI parses as JSON: ``application/json`` and ``application/*+json``."""
    headers: list[tuple[bytes, bytes]] = scope["headers"]
    for name, value in headers:
        if name == b"content-type":
            media_type = value.decode("latin-1").split(";", 1)[0].strip().lower()
            main, _, sub = media_type.partition("/")
            return main == "application" and (sub == "json" or sub.endswith("+json"))
    return False


class TextGuard:
    """Pure ASGI middleware (``app.add_middleware(TextGuard)``)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        issues = url_issues(scope)
        if not issues and _is_json(scope):
            messages: list[Message] = []
            while True:
                message = await receive()
                messages.append(message)
                if message["type"] != "http.request" or not message.get("more_body", False):
                    break
            issues = body_issues(
                b"".join(m.get("body", b"") for m in messages if m["type"] == "http.request")
            )
            receive = _replay(messages, receive)
        if issues:
            response = problem_response(
                Request(scope), 422, "validation-error", "Invalid input", None, errors=issues
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def _replay(messages: list[Message], receive: Receive) -> Receive:
    pending = list(messages)

    async def replay() -> Message:
        return pending.pop(0) if pending else await receive()

    return replay
