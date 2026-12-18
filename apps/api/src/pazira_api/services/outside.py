"""What Pazira does with the first week outside Pazira: Resana calendar invitations, and the
welcome letter from the company's own mailbox.

Nothing here is needed for onboarding to work; each part has its own switch and is off by default
(``PAZIRA_CALENDAR_INVITES``, ``PAZIRA_LEGACY_MAILBOX``). With the first on, every item of the
published first week becomes an event in Resana Core's calendar (``POST /connectors/calendar/…``):
Core mails each attendee an invitation (an ``.ics`` file) and sends updates and cancellations when
the item changes. The event is keyed on the item (``source_ref``), so publishing again updates the
event and never makes a second one. When Core refuses or is down, the first week is still published
and people are still told through Core's notifications.

The mailbox letter needs the previous Core's integrations hub (a company's connected Google
account); Core v2 has no such endpoint. See docs/adr/0019-features-that-need-the-previous-core.md.
"""

from datetime import datetime, timedelta
from typing import Any

import structlog

from pazira_api.domain.calendar import TEHRAN
from pazira_api.errors import Problem
from pazira_api.models import AgendaItem, NewHire
from pazira_api.services.context import Ctx

log = structlog.get_logger()

DEFAULT_MINUTES = 30
CORE_EVENT = "cal_"  # ids of Core's calendar events; an item booked through Vaght has its own
WELCOME = {
    "fa": (
        "خوش آمدید — برنامه‌ی هفته‌ی اول شما",
        "{name} عزیز، سلام\n\nبرنامه‌ی هفته‌ی اول شما آماده است. روز اول:\n{lines}\n\n"
        "برنامه‌ی کامل: {link}",
    ),
    "en": (
        "Welcome — your first week",
        "Hello {name},\n\nYour first week is planned. On your first day:\n{lines}\n\n"
        "The whole plan: {link}",
    ),
}


def source_ref(item: AgendaItem) -> str:
    """The same item never becomes two calendar events: Core updates the one with this reference."""
    return f"pazira:{item.id}"


def _in_core(item: AgendaItem) -> bool:
    return bool(item.calendar_event_id and item.calendar_event_id.startswith(CORE_EVENT))


async def _attendees(ctx: Ctx, hire: NewHire, item: AgendaItem) -> dict[str, Any]:
    """Colleagues are Resana people; the new hire is one too once they have an account, and an
    address otherwise."""
    users = [str(user_id).removeprefix("user:") for user_id in item.with_user_ids]
    external: list[dict[str, str]] = []
    if hire.resana_user_id:
        users.append(hire.resana_user_id.removeprefix("user:"))
    elif hire.email_cipher:
        external.append({"email": ctx.dec(hire.email_cipher), "name": hire.name_fa})
    return {"attendee_user_ids": sorted(set(users)), "external_attendees": external}


async def _calendar(ctx: Ctx, action: str, body: dict[str, Any], key: str) -> dict[str, Any] | None:
    try:
        return await ctx.platform.calendar_action(
            org_id=ctx.tenant_id, action=action, body=body, idempotency_key=key
        )
    except Problem as exc:
        log.warning("calendar_action_failed", action=action, error=exc.slug)
        return None


async def put_in_calendar(
    ctx: Ctx, hire: NewHire, items: list[AgendaItem], *, changed: bool = False
) -> int:
    """Make the events of these items, or with ``changed`` update the ones that exist (Core
    tells the attendees what moved); returns how many Core confirmed. An item Core refuses
    (an event is at most 12 hours long) is left out and the others still go."""
    if not ctx.settings.calendar_invites:
        return 0
    made = 0
    for item in items:
        if item.calendar_event_id and (not _in_core(item) or not changed):
            continue  # booked through Vaght, or already in the calendar
        end = item.ends_at or item.starts_at + timedelta(minutes=DEFAULT_MINUTES)
        body: dict[str, Any] = {
            "title": f"{item.title} — {hire.name_fa}",
            "description": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}",
            "start": item.starts_at.astimezone(TEHRAN).isoformat(),
            "end": end.astimezone(TEHRAN).isoformat(),
            "timezone": "Asia/Tehran",
            "source_ref": source_ref(item),
            **await _attendees(ctx, hire, item),
        }
        if item.place:
            body["location"] = item.place
        if item.meeting_url:
            body["meeting_url"] = item.meeting_url
        result = await _calendar(ctx, "create_event", body, f"agenda:{item.id}.{item.version}")
        if result is None:
            continue
        item.calendar_event_id = str(result.get("event_id") or "") or None
        made += 1
    if made:
        ctx.audit("agenda.calendar", hire.id, events=made)
    return made


async def remove_from_calendar(ctx: Ctx, item: AgendaItem) -> None:
    """Cancel the event of a removed item; Core tells its attendees."""
    if not ctx.settings.calendar_invites or not _in_core(item):
        return
    await _calendar(
        ctx,
        "cancel_event",
        {"event_id": item.calendar_event_id},
        f"agenda-cancel:{item.calendar_event_id}",
    )
    item.calendar_event_id = None


def _clock(moment: datetime) -> str:
    return moment.astimezone(TEHRAN).strftime("%H:%M")


async def welcome(ctx: Ctx, hire: NewHire, items: list[AgendaItem]) -> bool:
    """The welcome letter from the company's own mailbox (the previous Core's integrations hub);
    False when it is off or could not be sent, and then Core's own message is the one the new hire
    gets."""
    if not ctx.settings.legacy_mailbox or not hire.email_cipher:
        return False
    first_day = [i for i in items if i.starts_at.astimezone(TEHRAN).date() == hire.start_date]
    lines = "\n".join(
        f"- {_clock(item.starts_at)} {item.title}"
        + (f" ({item.place or item.meeting_url})" if item.place or item.meeting_url else "")
        for item in first_day or items[:3]
    )
    subject, body = WELCOME["en" if hire.language == "en" else "fa"]
    try:
        sent = await ctx.platform.integration_call(
            org_id=ctx.tenant_id,
            provider="google",
            action="send_mail",
            arguments={
                "to": ctx.dec(hire.email_cipher),
                "subject": subject,
                "text": body.format(
                    name=hire.name_fa,
                    lines=lines,
                    link=f"{str(ctx.settings.portal_url).rstrip('/')}/first-week",
                ),
            },
            idempotency_key=f"welcome:{hire.id}",
        )
    except Problem as exc:
        log.warning("mailbox_failed", error=exc.slug)
        return False
    if sent is None:
        return False
    ctx.audit("agenda.welcome_mail", hire.id)
    return True
