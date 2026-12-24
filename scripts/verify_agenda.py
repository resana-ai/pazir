"""Disposable OpenSandbox check using real Core, Vaght, Pazira and both databases."""

import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import httpx

from pazira_api.events.consumer import handle
from pazira_api.events.handlers import HANDLERS
from pazira_api.runtime import Runtime


async def verify_agenda(
    runtime: Runtime,
    pazira: httpx.AsyncClient,
    new_hire_id: str,
    vaght: httpx.AsyncClient,
    vaght_auth: dict[str, str],
    vaght_db: asyncpg.Connection,
) -> None:
    """The clients target disposable instances. The first includes Pazira user auth."""

    async def post(
        client: httpx.AsyncClient,
        path: str,
        body: dict[str, Any],
        *,
        private: bool = False,
    ) -> dict[str, Any]:
        headers = {"Idempotency-Key": secrets.token_hex(16)}
        if private:
            headers.update(vaght_auth)
        response = await client.post("/v1/" + path, json=body, headers=headers)
        if response.status_code not in (200, 201):
            raise RuntimeError(f"{path.split('/')[0]} request failed {response.status_code}")
        return dict(response.json())

    agenda = f"new-hires/{new_hire_id}/agenda"
    now = datetime.now(UTC)
    item = (
        await post(
            pazira,
            agenda,
            {
                "title": "First week welcome",
                "starts_at": (now + timedelta(days=4)).isoformat(),
            },
        )
    )["items"][0]
    ref = "pazira:" + item["id"]
    await post(
        vaght,
        "host",
        {
            "username": "test" + secrets.token_hex(4),
            "display_name": "Ada Demo",
            "time_zone": "Asia/Tehran",
        },
        private=True,
    )
    event = await post(
        vaght,
        "event-types",
        {
            "slug": "welcome",
            "title": "First week",
            "durations": [60],
            "locations": [{"kind": "custom", "label": "Meet", "url": "https://meet.example/start"}],
            "min_notice_min": 60,
            "buffer_after": 0,
        },
        private=True,
    )
    link = await post(
        vaght,
        "scheduling-links",
        {
            "event_type_id": event["id"],
            "external_ref": ref,
        },
        private=True,
    )
    code = link["url"].rsplit("/", 1)[-1]
    response = await vaght.get(
        f"/v1/public/event-types/{event['id']}/slots",
        params={
            "from": (now.date() + timedelta(days=2)).isoformat(),
            "to": (now.date() + timedelta(days=8)).isoformat(),
            "tz": "Asia/Tehran",
        },
    )
    slots = [slot["start"] for day in response.json()["days"] for slot in day["slots"]]
    first = await post(
        vaght,
        f"public/links/{code}/select",
        {
            "start": slots[0],
            "guest": {
                "name": "Test Guest",
                "phone": "09351112233",
                "time_zone": "Asia/Tehran",
                "locale": "fa",
            },
        },
    )

    async def deliver(action: str, booking: dict[str, Any]) -> None:
        events = await vaght_db.fetch(
            "SELECT payload FROM outbox WHERE topic='vaght.booking' ORDER BY created_at DESC"
        )
        raw = next(
            row["payload"]
            for row in events
            if json.loads(row["payload"])["type"] == f"vaght.booking.{action}"
            and json.loads(row["payload"])["data"]["booking_id"] == booking["id"]
        )
        if not await handle(runtime, HANDLERS, raw) or await handle(runtime, HANDLERS, raw):
            raise RuntimeError("Outbox replay failed")
        items = (await pazira.get("/v1/" + agenda)).json()["items"]
        found = next((row for row in items if row["id"] == item["id"]), None)
        if action == "cancelled":
            if found is not None:
                raise RuntimeError("Cancelled meeting remains in agenda")
        elif not found or any(
            datetime.fromisoformat(found[k + "s_at"]) != datetime.fromisoformat(booking[k])
            for k in ("start", "end")
        ):
            raise RuntimeError(f"Incorrect agenda after booking {action}")
        print(f"Verified Vaght booking {action}, Pazira agenda and duplicate handling")

    await deliver("created", first)
    manage = "public/bookings/" + first["manage_url"].rsplit("/", 1)[-1]
    moved = await post(vaght, manage + "/reschedule", {"start": slots[8]})
    await deliver("rescheduled", moved)
    await post(vaght, manage + "/cancel", {"reason_code": "other"})
    await deliver("cancelled", moved)
