"""Messages through Core ``comms`` (quiet hours, channel preferences, SMS failover).

Rule of the product doc (§3 "اعلان‌ها"): no amount, national id, Sheba or document content ever
goes into SMS or a messenger. Message data therefore carries names, titles, dates and links only;
``SAFE_KEYS`` is enforced so a careless caller cannot add anything else.
"""

import hashlib
from datetime import date, datetime
from typing import Any

import structlog

from pazira_api.domain.calendar import TEHRAN
from pazira_api.platform import Platform
from pazira_api.platform.models import Channel, Notification, Recipient
from pazira_common.jalali import to_jalali
from pazira_common.persian import to_persian_digits

log = structlog.get_logger()

SAFE_KEYS = frozenset(
    {
        "new_hire_name",
        "company",
        "position_title",
        "start_date",
        "due_date",
        "deadline",
        "task_title",
        "document_title",
        "reason",
        "link",
        "count",
        "milestone",
        "days",
        "time",
        "address",
        "buddy_name",
        "manager_name",
        "signatory_name",
        "gaps",
        "message",
        "contract_title",
        "status",
    }
)

# shown as Jalali dates and Tehran clock times in the recipient's language: Core's templates print
# values as they are
DATE_KEYS = frozenset({"start_date", "due_date", "deadline"})
TIME_KEYS = frozenset({"time"})


def _written(key: str, value: str, locale: str) -> str:
    """A date or time value as people read it; anything that is not one stays as it is."""
    try:
        if key in DATE_KEYS:
            return to_jalali(date.fromisoformat(value[:10])).format(locale)
        if key in TIME_KEYS:
            return datetime.fromisoformat(value).astimezone(TEHRAN).strftime("%H:%M")
    except ValueError:
        return value
    return value


def displayed(data: dict[str, Any], locale: str) -> dict[str, Any]:
    """``data`` with ISO dates and times written for people (``2026-12-20`` → ``۲۹ آذر ۱۴۰۵``)."""
    out: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, str) and value and key in DATE_KEYS | TIME_KEYS:
            written = _written(key, value, locale)
            value = to_persian_digits(written) if locale == "fa" and written != value else written
        out[key] = value
    return out


def per_recipient(
    key: str | None, *, user_id: str | None, phone: str | None, email: str | None
) -> str | None:
    """``key`` for one person: a message to several people is several messages, and Core keeps
    one answer per Idempotency-Key, so a key shared by recipients would reach only the first."""
    if not key:
        return None
    who = user_id or hashlib.sha256(f"{phone or ''}|{email or ''}".encode()).hexdigest()[:16]
    return key if key.endswith(f":{who}") else f"{key}:{who}"


async def send(
    platform: Platform,
    *,
    template: str,
    org_id: str | None,
    user_id: str | None = None,
    phone: str | None = None,
    email: str | None = None,
    locale: str = "fa",
    channels: list[Channel] | None = None,
    data: dict[str, Any] | None = None,
    key: str | None = None,
    urgent: bool = False,
) -> str | None:
    """Send one message; returns the Core message id, or None when there is nobody to tell."""
    if not (user_id or phone or email):
        return None
    payload = {k: v for k, v in (data or {}).items() if k in SAFE_KEYS}
    dropped = set(data or {}) - SAFE_KEYS
    if dropped:
        log.warning("notification_fields_dropped", template=template, fields=sorted(dropped))
    lang = "en" if locale == "en" else "fa"
    payload = displayed(payload, lang)
    return await platform.notify(
        Notification(
            recipient=Recipient(user_id=user_id, phone=phone, email=email, locale=lang),
            template=f"pazira.{template}",
            data=payload,
            channels=channels or ["in_app", "email"],
            org_id=org_id,
            respect_quiet_hours=not urgent,
            idempotency_key=per_recipient(key, user_id=user_id, phone=phone, email=email),
        )
    )
