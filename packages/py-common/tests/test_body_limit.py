"""A request larger than the limit is refused before the application reads it."""

import json
from typing import Any

import pytest

from pazira_common.body_limit import BodyLimit

pytestmark = pytest.mark.anyio


async def call(
    app: Any, headers: dict[str, str], chunks: list[bytes]
) -> tuple[int, dict[str, Any]]:
    sent: list[Any] = []
    queue = [
        {"type": "http.request", "body": chunk, "more_body": index < len(chunks) - 1}
        for index, chunk in enumerate(chunks)
    ]

    async def receive() -> Any:
        return queue.pop(0) if queue else {"type": "http.disconnect"}

    async def send(message: Any) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
    }
    await app(scope, receive, send)
    body = b"".join(m.get("body", b"") for m in sent)
    return sent[0]["status"], json.loads(body or b"{}")


async def reads(scope: Any, receive: Any, send: Any) -> None:
    total = 0
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            raise RuntimeError("the body ended early")
        total += len(message["body"])
        if not message.get("more_body"):
            break
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": json.dumps({"read": total}).encode()})


@pytest.mark.parametrize(
    ("headers", "chunks", "status"),
    [
        ({"content-length": "10"}, [b"x" * 10], 200),
        ({"content-length": "11"}, [b"x" * 11], 413),
        ({"content-length": "-1"}, [b"x"], 413),
        ({}, [b"x" * 6, b"x" * 6], 413),
        ({"content-length": "5"}, [b"x" * 6, b"x" * 6], 413),
        ({"content-type": "multipart/form-data; boundary=a"}, [b"x" * 6, b"x" * 6], 200),
        ({"content-type": "multipart/form-data; boundary=a"}, [b"x" * 21], 413),
    ],
)
async def test_a_body_over_the_limit_is_refused(
    headers: dict[str, str], chunks: list[bytes], status: int
) -> None:
    got, body = await call(BodyLimit(reads, limit=10, file_limit=20), headers, chunks)
    assert got == status
    if status == 413:
        assert body["code"] == "payload-too-large"


async def test_the_refusal_speaks_the_language_of_the_person() -> None:
    _, body = await call(
        BodyLimit(reads, limit=1), {"accept-language": "fa-IR", "content-length": "9"}, [b"x" * 9]
    )
    assert body["title"] == "حجم درخواست بیش از حد مجاز است"


async def test_another_error_is_still_raised() -> None:
    async def broken(scope: Any, receive: Any, send: Any) -> None:
        raise RuntimeError("a fault of its own")

    with pytest.raises(RuntimeError, match="a fault of its own"):
        await call(BodyLimit(broken), {}, [b""])
