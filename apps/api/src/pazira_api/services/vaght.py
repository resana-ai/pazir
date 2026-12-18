"""Read only meeting times from a booking explicitly linked to one Pazira agenda item."""

import re
from datetime import datetime

import httpx
from pydantic import AwareDatetime, BaseModel

from pazira_api.settings import Settings


class Meeting(BaseModel):
    booking_id: str
    status: str
    starts_at: AwareDatetime
    ends_at: AwareDatetime


def target_id(ref: object) -> str | None:
    if not isinstance(ref, str) or not re.fullmatch(r"pazira:agd_[A-Za-z0-9]{1,36}", ref):
        return None
    return ref.removeprefix("pazira:")


async def meeting_times(
    settings: Settings,
    org_id: str,
    item_id: str,
    booking_id: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[datetime, datetime] | None:
    """Use a separate token so the calendar never receives our privileged Core token."""
    if not settings.vaght_api_url or not settings.platform_token_url:
        return None
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", booking_id):
        return None
    async with httpx.AsyncClient(
        timeout=settings.platform_timeout_seconds, transport=transport
    ) as client:
        token = await client.post(
            str(settings.platform_token_url),
            data={"grant_type": "client_credentials", "scope": "vaght.agenda:read"},
            auth=(
                settings.platform_client_id,
                settings.platform_client_secret.get_secret_value(),
            ),
        )
        token.raise_for_status()
        origin = str(settings.vaght_api_url).rstrip("/")
        response = await client.get(
            f"{origin}/v1/partners/pazira/bookings/{booking_id}",
            params={"external_ref": f"pazira:{item_id}"},
            headers={
                "Authorization": f"Bearer {token.json()['access_token']}",
                "X-Resana-Org": org_id,
            },
        )
        if response.status_code == 404:
            return None  # deleted, stale or unlinked
        response.raise_for_status()
        meeting = Meeting.model_validate(response.json())
        if (
            meeting.booking_id != booking_id
            or meeting.status != "confirmed"
            or meeting.ends_at <= meeting.starts_at
        ):
            return None
        return meeting.starts_at, meeting.ends_at
