"""Privacy, stale messages, and rescheduling a linked first-week meeting."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from pazira_api.events import handlers
from pazira_api.models import AgendaItem
from pazira_api.services.vaght import meeting_times, target_id
from pazira_api.settings import Settings

pytestmark = pytest.mark.anyio

START = datetime(2027, 1, 2, 8, tzinfo=UTC)
END = START + timedelta(hours=1)


@pytest.mark.parametrize("ref", [None, "", "kadr:agd_1", "pazira:other", "pazira:agd_a/b"])
async def test_unrelated_meetings_are_ignored(ref: str | None) -> None:
    assert target_id(ref) is None


@pytest.mark.parametrize("status", ["confirmed", "cancelled", "missing", "different", "reversed"])
async def test_scoped_lookup(status: str) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.host == "core.test":
            assert request.headers["authorization"].startswith("Basic ")
            assert b"scope=vaght.agenda%3Aread" in request.content
            return httpx.Response(200, json={"access_token": "scoped"})
        assert request.url.host == "vaght.test"
        assert request.url.path == "/v1/partners/pazira/bookings/bkg_2"
        assert request.url.params["external_ref"] == "pazira:agd_1"
        assert request.headers["authorization"] == "Bearer scoped"
        assert request.headers["x-resana-org"] == "org_a"
        if status == "missing":
            return httpx.Response(404)
        return httpx.Response(
            200,
            json={
                "booking_id": "bkg_2" if status != "different" else "bkg_3",
                "status": "cancelled" if status == "cancelled" else "confirmed",
                "starts_at": START.isoformat(),
                "ends_at": (START if status == "reversed" else END).isoformat(),
            },
        )

    settings = Settings(
        database_url="postgresql+asyncpg://u:p@db/x",
        oidc_issuer="https://core.test",
        oidc_jwks_url="https://core.test/jwks",
        secret_key="s" * 40,
        platform_token_url="https://core.test/token",
        vaght_api_url="https://vaght.test",
    )
    times = await meeting_times(
        settings, "org_a", "agd_1", "bkg_2", transport=httpx.MockTransport(handle)
    )
    assert times == ((START, END) if status == "confirmed" else None)


async def test_delivery_chain(monkeypatch: pytest.MonkeyPatch) -> None:
    item = AgendaItem(
        tenant_id="org_a",
        id="agd_1",
        new_hire_id="nh_1",
        title="Arrival",
        starts_at=START,
        version=1,
    )
    runtime = SimpleNamespace(settings=object())
    session = AsyncMock()
    rows = Mock()
    rows.first.return_value = item
    session.scalars.return_value = rows
    lookup = AsyncMock(return_value=(START, END))
    monkeypatch.setattr(handlers, "meeting_times", lookup)
    monkeypatch.setattr(handlers, "tenant_ctx", AsyncMock())

    async def deliver(action: str, booking: str, **extra: Any) -> None:
        data = {
            "booking_id": booking,
            "external_ref": "pazira:agd_1",
            "tenant_id": "org_a",
            **extra,
        }
        event = {"type": f"vaght.booking.{action}", "data": data}
        await handlers.on_vaght_booking(session, runtime, event)  # type: ignore[arg-type]

    await deliver("created", "bkg_1")
    assert item.calendar_event_id == "vaght:bkg_1"
    lookup.return_value = (START + timedelta(days=1), END + timedelta(days=1))
    await deliver("rescheduled", "bkg_2", previous_booking_id="bkg_1")
    assert item.calendar_event_id == "vaght:bkg_2"
    assert item.starts_at == START + timedelta(days=1)
    assert item.ends_at == END + timedelta(days=1)
    await deliver("rescheduled", "bkg_2", previous_booking_id="bkg_1")
    await deliver("created", "bkg_1")
    await deliver("cancelled", "bkg_1")
    assert lookup.await_count == 2
    assert item.version == 3
    session.delete.assert_not_called()
    await deliver("cancelled", "bkg_2")
    session.delete.assert_awaited_once_with(item)
