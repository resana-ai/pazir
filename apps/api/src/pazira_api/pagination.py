"""Cursor pagination (README §7).

``?limit=`` (default 20, max 100) and ``?cursor=`` → ``{"items": [...], "next_cursor": ...}``.
"""

import base64
import binascii
import json
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Any

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from pazira_api.errors import Problem


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None
    total: int | None = None


def encode_cursor(created_at: datetime, row_id: str) -> str:
    raw = json.dumps([created_at.isoformat(), row_id]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        created_at, row_id = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return datetime.fromisoformat(created_at), str(row_id)
    except (ValueError, TypeError, binascii.Error) as exc:
        raise Problem(400, "invalid-cursor", "Invalid cursor") from exc


Limit = Annotated[int, Query(ge=1, le=100, description="Page size (default 20, max 100)")]
Cursor = Annotated[
    str | None, Query(description="Opaque cursor from the previous page's next_cursor")
]


async def paginate[M](
    session: AsyncSession,
    stmt: Select[M],
    *,
    created_at: InstrumentedAttribute[datetime],
    id_: InstrumentedAttribute[str],
    limit: int,
    cursor: str | None,
) -> tuple[Sequence[M], str | None]:
    """Keyset pagination, newest first, stable under concurrent inserts."""
    if cursor:
        at, row_id = decode_cursor(cursor)
        stmt = stmt.where(or_(created_at < at, and_(created_at == at, id_ < row_id)))
    rows = list(
        (await session.scalars(stmt.order_by(created_at.desc(), id_.desc()).limit(limit + 1))).all()
    )
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        last: Any = rows[-1]
        next_cursor = encode_cursor(getattr(last, created_at.key), getattr(last, id_.key))
    return rows, next_cursor


async def total_of(session: AsyncSession, stmt: Select[Any]) -> int:
    """How many rows the filters leave, not only how many are on this page."""
    rows = stmt.order_by(None).subquery()
    return int(await session.scalar(select(func.count()).select_from(rows)) or 0)
