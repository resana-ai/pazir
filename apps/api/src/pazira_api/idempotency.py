"""``Idempotency-Key`` on effectful POSTs (README §7, handbook §6.5).

The key is scoped to the caller (org + subject), kept 24 h with a hash of the request body:
the same request returns the stored response; the same key with a different body is ``422
idempotency-key-reused``; a concurrent duplicate gets ``409 idempotency-in-progress``.
Authorized tenant and claimed portal requests commit an encrypted PostgreSQL receipt with the
write. Routes without a tenant use the existing Valkey or process-local reservation.
"""

import hashlib
import json
import time
from collections.abc import Callable, Coroutine
from contextlib import AsyncExitStack
from typing import Any, Protocol

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from redis.asyncio import Redis

from pazira_api.errors import Problem, problem_response
from pazira_api.receipts import Pending, ReplayResponseError

TTL_SECONDS = 24 * 3600
_PENDING = "__pending__"


class IdempotencyStore(Protocol):
    async def reserve(self, key: str, fingerprint: str) -> dict[str, Any] | None: ...
    async def complete(self, key: str, record: dict[str, Any]) -> None: ...
    async def release(self, key: str) -> None: ...


class MemoryStore:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, dict[str, Any]]] = {}

    async def reserve(self, key: str, fingerprint: str) -> dict[str, Any] | None:
        now = time.monotonic()
        current = self._data.get(key)
        if current and current[0] > now:
            return current[1]
        self._data[key] = (now + TTL_SECONDS, {"fingerprint": fingerprint, "status": _PENDING})
        return None

    async def complete(self, key: str, record: dict[str, Any]) -> None:
        self._data[key] = (time.monotonic() + TTL_SECONDS, record)

    async def release(self, key: str) -> None:
        self._data.pop(key, None)


class RedisStore:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def reserve(self, key: str, fingerprint: str) -> dict[str, Any] | None:
        pending = json.dumps({"fingerprint": fingerprint, "status": _PENDING})
        if await self._redis.set(f"idem:{key}", pending, nx=True, ex=TTL_SECONDS):
            return None
        raw = await self._redis.get(f"idem:{key}")
        # A failed request may release the key between SET NX and GET. A missing
        # value is never permission to run without our own reservation.
        return json.loads(raw) if raw else {"fingerprint": fingerprint, "status": _PENDING}

    async def complete(self, key: str, record: dict[str, Any]) -> None:
        await self._redis.set(f"idem:{key}", json.dumps(record), ex=TTL_SECONDS)

    async def release(self, key: str) -> None:
        await self._redis.delete(f"idem:{key}")


def _caller(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    org = request.headers.get("x-resana-org", "")
    # the token itself is not stored; its hash plus the org scopes the key to this caller
    return hashlib.sha256(f"{org}\0{auth}".encode()).hexdigest()[:32]


IDEMPOTENCY_HEADER: dict[str, Any] = {
    "name": "Idempotency-Key",
    "in": "header",
    "required": False,
    "description": (
        "Makes the POST safe to retry for 24 hours: the same key and body return the stored "
        "response with `Idempotent-Replayed: true`; the same key with another body is "
        "`422 idempotency-key-reused`."
    ),
    "schema": {"type": "string", "maxLength": 255},
}


class IdempotentRoute(APIRoute):
    """Route class: POSTs sending ``Idempotency-Key`` are deduplicated. Use on effectful routers."""

    def __init__(self, path: str, endpoint: Callable[..., Any], **kwargs: Any) -> None:
        if "POST" in {m.upper() for m in kwargs.get("methods") or ()}:
            extra = dict(kwargs.get("openapi_extra") or {})
            parameters = list(extra.get("parameters", []))
            if IDEMPOTENCY_HEADER not in parameters:  # documented once, also when re-included
                extra["parameters"] = [*parameters, IDEMPOTENCY_HEADER]
            kwargs["openapi_extra"] = extra
        super().__init__(path, endpoint, **kwargs)

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()
        tenant_route = any(
            getattr(dependency.call, "uses_tenant_receipt", False)
            for dependency in self.dependant.dependencies
        )

        async def route(request: Request) -> Response:
            key = request.headers.get("idempotency-key")
            if request.method != "POST" or not key:
                return await handler(request)
            if len(key) > 255:
                return problem_response(
                    request, 400, "invalid-idempotency-key", "Idempotency-Key too long"
                )
            store: IdempotencyStore = request.app.state.idempotency
            body = await request.body()
            target = request.url.path.encode()
            if query := request.scope.get("query_string"):
                target += b"\0" + query
            fingerprint = hashlib.sha256(target + b"\0" + body).hexdigest()
            if tenant_route:
                # Authentication, active roles and ownership checks run in the normal
                # dependency before any saved response can be read.
                try:
                    async with AsyncExitStack() as stack:
                        # Only a pin ID is returned. Default every other response to
                        # potentially containing personal data, including new endpoints.
                        pending = Pending(
                            key,
                            fingerprint,
                            stack,
                            erase_with_hires=request.url.path != "/v1/saved-hire-views",
                        )
                        request.state.pending_receipt = pending
                        response = await handler(request)
                        await pending.save(response, TTL_SECONDS)
                except ReplayResponseError as replay:
                    return replay.response
                else:
                    return response
                finally:
                    if hasattr(request.state, "pending_receipt"):
                        del request.state.pending_receipt
            scoped = f"{_caller(request)}:{key}"
            existing = await store.reserve(scoped, fingerprint)
            if existing is not None:
                if existing["fingerprint"] != fingerprint:
                    return problem_response(
                        request, 422, "idempotency-key-reused", "Idempotency-Key reused"
                    )
                if existing["status"] == _PENDING:
                    return problem_response(
                        request, 409, "idempotency-in-progress", "Request still in progress"
                    )
                headers = {**existing["headers"], "Idempotent-Replayed": "true"}
                return Response(
                    existing["body"].encode("latin-1"),
                    status_code=existing["status"],
                    headers=headers,
                )
            try:
                response = await handler(request)
            except Problem, RequestValidationError:
                await store.release(scoped)
                raise
            if response.status_code >= 400:
                await store.release(scoped)
                return response
            raw = bytes(response.body) if hasattr(response, "body") else b""
            headers = {
                k: v
                for k, v in response.headers.items()
                if k.lower() in {"content-type", "etag", "location"}
            }
            await store.complete(
                scoped,
                {
                    "fingerprint": fingerprint,
                    "status": response.status_code,
                    "headers": headers,
                    "body": raw.decode("latin-1"),
                },
            )
            return response

        return route
