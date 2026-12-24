"""Run only against a disposable hire with an authenticated Pazira HR client.

The caller supplies an independent authorized tenant client for the isolation check.
The test creates a follow-up for the caller and never specifies an external recipient.
"""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx


async def verify_task_followthrough(
    client: httpx.AsyncClient, other_org: httpx.AsyncClient, hire_id: str
) -> dict[str, Any]:
    today = datetime.now(UTC).astimezone(ZoneInfo("Asia/Tehran")).date()
    overdue = (today - timedelta(days=1)).isoformat()
    tomorrow = (today + timedelta(days=1)).isoformat()
    created = await client.post(
        f"/v1/new-hires/{hire_id}/tasks",
        json={
            "title_fa": "بررسی دسترسی به ابزارها",
            "title_en": "Review workspace access",
            "due_date": overdue,
            "owner_role": "hr",
            "required": True,
        },
        headers={"Idempotency-Key": secrets.token_hex(16)},
    )
    created.raise_for_status()
    task_id = created.json()["id"]
    path = f"/v1/tasks/{task_id}"

    async def overdue_ids() -> set[str]:
        response = await client.get(
            "/v1/tasks", params={"status": "overdue", "new_hire_id": hire_id, "mine": "true"}
        )
        response.raise_for_status()
        return {row["id"] for row in response.json()["items"]}

    if task_id not in await overdue_ids():
        raise RuntimeError("Overdue follow-up missing")
    for operation in (
        await other_org.get(path),
        await other_org.patch(path, json={"status": "done"}),
    ):
        if operation.status_code != 404:
            raise RuntimeError(f"Expected cross-tenant isolation, got {operation.status_code}")
    current = await client.get(path)
    old = {"If-Match": current.headers["etag"]}
    saved = await client.patch(
        path, headers=old, json={"due_date": tomorrow, "notes": "Waiting for workspace approval"}
    )
    saved.raise_for_status()
    if task_id in await overdue_ids():
        raise RuntimeError("Rescheduled task is still overdue")
    conflict = await client.patch(path, headers=old, json={"notes": "Obsolete draft"})
    if conflict.status_code != 412:
        raise RuntimeError("Stale save succeeded")
    closed = await client.patch(
        path, headers={"If-Match": saved.headers["etag"]}, json={"status": "done"}
    )
    closed.raise_for_status()
    if not closed.json()["completed_at"] or not closed.json()["completed_by"]:
        raise RuntimeError("Missing completion record")
    reopened = await client.patch(
        path,
        headers={"If-Match": closed.headers["etag"]},
        json={"status": "pending", "due_date": overdue},
    )
    reopened.raise_for_status()
    latest = (await client.get(path)).json()
    if (
        latest["completed_at"] is not None
        or latest["status"] != "pending"
        or latest["notes"] != "Waiting for workspace approval"
        or task_id not in await overdue_ids()
    ):
        raise RuntimeError("Incorrect reopened state")
    return dict(latest)
