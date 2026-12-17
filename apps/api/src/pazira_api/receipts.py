"""HTTP receipts for organization and claimed-portal writes.

A successful response, the tenant write and its outbox share a single transaction.
Credentials never enter a receipt. Access and portal consent are checked on each request.
"""

import hashlib
import json
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from fastapi import Request, Response
from sqlalchemy import delete, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.errors import Problem
from pazira_api.models import HttpReceipt

if TYPE_CHECKING:
    from pazira_api.services.context import Ctx


class ReplayResponseError(Exception):
    def __init__(self, response: Response) -> None:
        super().__init__("idempotent replay")
        self.response = response


def _digest(*values: Any) -> str:
    return hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


@dataclass
class Pending:
    key: str
    fingerprint: str
    stack: AsyncExitStack
    erase_with_hires: bool = True
    ctx: Ctx | None = field(default=None, repr=False)
    identity: str = ""
    authority: str = ""

    async def check(self, ctx: Ctx, *, portal: str = "") -> None:
        if self.ctx is not None:
            raise RuntimeError("multiple tenant transactions in one keyed request")
        if not ctx.tenant_id:
            raise RuntimeError("missing tenant for replay")
        self.ctx = ctx
        self.identity = _digest(ctx.tenant_id, ctx.actor, ctx.principal.agent, portal, self.key)
        self.authority = _digest(sorted(ctx.access.relations), sorted(ctx.principal.scopes))
        if self.erase_with_hires:
            # Coordinate with a DSR in another transaction. Shared locks let
            # independent writes proceed in parallel without losing an erasure.
            await ctx.session.execute(
                text("SELECT pg_advisory_xact_lock_shared(hashtextextended(:name, 1))"),
                {"name": f"pazira:erase:{ctx.tenant_id}"},
            )
        lock = await ctx.session.scalar(
            text("SELECT pg_try_advisory_xact_lock(hashtextextended(:name, 0))"),
            {"name": f"pazira:http:{self.identity}"},
        )
        if not lock:
            raise Problem(409, "idempotency-in-progress", "Request still in progress")
        await ctx.session.execute(
            delete(HttpReceipt).where(
                HttpReceipt.id == self.identity, HttpReceipt.expires_at <= ctx.now
            )
        )
        stored = await ctx.session.get(HttpReceipt, self.identity)
        if stored is None:
            return
        if stored.authority != self.authority:
            raise Problem(403, "forbidden", "Permissions changed since the original request")
        if stored.request_hash != self.fingerprint:
            raise Problem(422, "idempotency-key-reused", "Idempotency-Key reused")
        if stored.payload is None:
            raise Problem(
                409,
                "receipt-redacted",
                "This request was completed. Refresh the page to review the current record.",
                refresh_required=True,
            )
        result = json.loads(ctx.dec(stored.payload))
        raise ReplayResponseError(
            Response(
                result["body"].encode("latin-1"),
                status_code=result["status"],
                headers={**result["headers"], "Idempotent-Replayed": "true"},
            )
        )

    async def save(self, response: Response, ttl_seconds: int) -> None:
        ctx = self.ctx
        if ctx is None:
            raise RuntimeError("missing tenant transaction for receipt")
        if response.status_code >= 400:
            await ctx.session.rollback()
            return
        body = bytes(response.body) if hasattr(response, "body") else b""
        result = {
            "status": response.status_code,
            "headers": {
                k: v
                for k, v in response.headers.items()
                if k.lower() in {"content-type", "etag", "location"}
            },
            "body": body.decode("latin-1"),
        }
        ctx.session.add(
            HttpReceipt(
                id=self.identity,
                tenant_id=ctx.tenant_id,
                request_hash=self.fingerprint,
                authority=self.authority,
                payload=ctx.enc(json.dumps(result, ensure_ascii=False)),
                erase_with_hires=self.erase_with_hires,
                expires_at=ctx.now + timedelta(seconds=ttl_seconds),
            )
        )
        await ctx.session.flush()


@asynccontextmanager
async def transaction(request: Request) -> AsyncIterator[AsyncSession]:
    sessions = request.app.state.sessionmaker
    pending: Pending | None = getattr(request.state, "pending_receipt", None)
    if pending is None:
        async with sessions() as session, session.begin():
            yield session
        return
    session = await pending.stack.enter_async_context(sessions())
    await pending.stack.enter_async_context(session.begin())
    yield session


async def check_receipt(request: Request, ctx: Ctx, *, portal: str = "") -> None:
    pending: Pending | None = getattr(request.state, "pending_receipt", None)
    if pending is not None:
        await pending.check(ctx, portal=portal)


async def redact_responses(ctx: Ctx) -> None:
    """Erase response bodies without reopening completed keys during their retry window."""
    await ctx.session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:name, 1))"),
        {"name": f"pazira:erase:{ctx.tenant_id}"},
    )
    await ctx.session.execute(
        update(HttpReceipt)
        .where(
            HttpReceipt.tenant_id == ctx.tenant_id,
            HttpReceipt.erase_with_hires.is_(True),
            HttpReceipt.payload.is_not(None),
        )
        .values(payload=None)
    )
