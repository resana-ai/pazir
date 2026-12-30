"""The board's search, filters and count cover every new hire."""

import secrets
import time
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import insert

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import tehran_today
from pazira_api.ids import new_id
from pazira_api.models.people import NewHire

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG = "org_local"


async def test_every_new_hire_is_found(client: AsyncClient, app: FastAPI) -> None:
    mark = secrets.token_hex(4)
    start_date = tehran_today() + timedelta(days=5)
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        for offset in range(0, 10_000, 500):
            await session.execute(
                insert(NewHire),
                [
                    {
                        "id": new_id("nh"),
                        "tenant_id": ORG,
                        "name_fa": "آرش میرزایی‌نژاد" if n == 0 else f"همکار {n}",
                        "name_search": "",
                        "mobile_cipher": "x",
                        "mobile_key": f"{mark}{n}",
                        "mobile_masked": "0912***0000",
                        "position_title": "سرآشپز شیفت ۲" if n == 0 else "فروشنده",
                        "department": f"آشپزخانه {mark}" if n == 0 else mark,
                        "start_date": start_date,
                        "status": "invited",
                        "readiness": "ready" if n % 2 else "blocked",
                    }
                    for n in range(offset, offset + 500)
                ],
            )

    async def ask(**query: Any) -> dict[str, Any]:
        started = time.monotonic()
        answer = await client.get("/v1/new-hires", params=query)
        assert answer.status_code == 200, answer.text
        assert time.monotonic() - started < 1, query
        return dict(answer.json())

    for words in ("ارش", "ميرزايي نژاد", "آشپز میرزایی", "شیفت 2"):
        found = await ask(q=f"{words} {mark}")
        assert (found["total"], found["items"][0]["name_fa"]) == (1, "آرش میرزایی‌نژاد"), words
    both = await ask(department=mark, readiness="ready", status="invited", limit=100)
    assert (both["total"], len(both["items"])) == (5_000, 100)
    assert both["next_cursor"]
    following = await ask(
        department=mark, readiness="ready", status="invited", limit=100, cursor=both["next_cursor"]
    )
    assert following["total"] == 5_000
    assert len({row["id"] for row in both["items"] + following["items"]}) == 200
    for strange in ("%", "_", "'; --"):
        assert (await ask(q=strange))["total"] == 0, strange
