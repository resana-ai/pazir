"""No request may send more than it needs: a file or form has 12 MB, everything else 4 MB."""

import json
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
App = Callable[[Scope, Receive, Send], Awaitable[None]]

LIMIT = 4 * 1024 * 1024
FILE_LIMIT = 12 * 1024 * 1024  # the largest file is 10 MB, with the form around it
FILES = (b"multipart/form-data", b"application/octet-stream", b"application/pdf", b"image/")


class BodyLimit:
    """Answers 413 before the application reads the body. Counts what really arrives, so a missing
    or false Content-Length does not help."""

    def __init__(self, app: App, limit: int = LIMIT, file_limit: int = FILE_LIMIT) -> None:
        self.app = app
        self.limit = limit
        self.file_limit = file_limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        kind = headers.get(b"content-type", b"").lower()
        limit = self.file_limit if kind.startswith(FILES) else self.limit
        declared = headers.get(b"content-length", b"0")
        if not declared.isdigit() or int(declared) > limit:
            await refuse(headers, send)
            return
        seen = 0
        over = started = False

        async def counted() -> Message:
            nonlocal seen, over
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > limit:  # sent without a length, or with a false one
                over = True
                return {"type": "http.disconnect"}
            return message

        async def answered(message: Message) -> None:
            nonlocal started
            if over and not started:
                return
            started = True
            await send(message)

        try:
            await self.app(scope, counted, answered)
        except Exception:
            if not over or started:
                raise
        if over and not started:
            await refuse(headers, send)


async def refuse(headers: dict[bytes, bytes], send: Send) -> None:
    persian = headers.get(b"accept-language", b"").lower().startswith(b"fa")
    title = "حجم درخواست بیش از حد مجاز است" if persian else "The request is too large"
    body = json.dumps(
        {"type": "about:blank", "title": title, "status": 413, "code": "payload-too-large"},
        ensure_ascii=False,
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/problem+json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
