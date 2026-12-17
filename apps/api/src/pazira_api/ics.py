"""Minimal iCalendar (RFC 5545) writer for task due dates and the first-week agenda."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta


@dataclass(frozen=True)
class IcsEvent:
    uid: str
    summary: str
    start: datetime | date
    end: datetime | date | None = None
    location: str | None = None
    url: str | None = None


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> list[str]:
    """Lines longer than 75 octets continue on the next line after a space."""
    raw = line.encode()
    if len(raw) <= 75:
        return [line]
    parts: list[str] = []
    current = b""
    for char in line:
        encoded = char.encode()
        if len(current) + len(encoded) > (75 if not parts else 74):
            parts.append(current.decode())
            current = b""
        current += encoded
    parts.append(current.decode())
    return [parts[0], *(" " + p for p in parts[1:])]


def _stamp(value: datetime | date) -> str:
    if isinstance(value, datetime):
        return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    return value.strftime("%Y%m%d")


def calendar(name: str, events: Iterable[IcsEvent], now: datetime | None = None) -> str:
    stamp = _stamp(now or datetime.now(UTC))
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Resana AI//Pazira//FA",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_escape(name)}",
    ]
    for event in events:
        all_day = not isinstance(event.start, datetime)
        end = event.end or (
            event.start + timedelta(days=1) if all_day else event.start + timedelta(hours=1)
        )
        lines += ["BEGIN:VEVENT", f"UID:{event.uid}", f"DTSTAMP:{stamp}"]
        if all_day:
            lines += [
                f"DTSTART;VALUE=DATE:{_stamp(event.start)}",
                f"DTEND;VALUE=DATE:{_stamp(end)}",
            ]
        else:
            lines += [f"DTSTART:{_stamp(event.start)}", f"DTEND:{_stamp(end)}"]
        lines.append(f"SUMMARY:{_escape(event.summary)}")
        if event.location:
            lines.append(f"LOCATION:{_escape(event.location)}")
        if event.url:
            lines.append(f"URL:{event.url}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    folded = [part for line in lines for part in _fold(line)]
    return "\r\n".join(folded) + "\r\n"
