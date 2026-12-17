"""Working days in Tehran: weekends, official and organisation holidays, quiet hours.

Every relative deadline in Pazira (task offsets, check-ins, reminders) is counted in the
organisation's working days, and every scheduled message lands inside business hours.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TEHRAN = ZoneInfo("Asia/Tehran")
FRIDAY = 4  # date.weekday(): Monday = 0
# The years a person may enter: offsets, months and reminders counted from them stay far from the
# ends of Python's calendar, where date arithmetic overflows.
FIRST_YEAR, LAST_YEAR = 1900, 2100


def plausible(day: date) -> bool:
    return FIRST_YEAR <= day.year <= LAST_YEAR


@dataclass(frozen=True)
class WorkCalendar:
    holidays: frozenset[date] = field(default_factory=frozenset)
    weekend: frozenset[int] = frozenset({FRIDAY})

    @classmethod
    def of(cls, holidays: Iterable[date], weekend: Iterable[int] = (FRIDAY,)) -> WorkCalendar:
        return cls(frozenset(holidays), frozenset(weekend))

    def is_working_day(self, day: date) -> bool:
        return day.weekday() not in self.weekend and day not in self.holidays

    def next_working_day(self, day: date) -> date:
        """``day`` itself when it is a working day, otherwise the next one."""
        while not self.is_working_day(day):
            day += timedelta(days=1)
        return day

    def previous_working_day(self, day: date) -> date:
        while not self.is_working_day(day):
            day -= timedelta(days=1)
        return day

    def add_working_days(self, day: date, offset: int) -> date:
        """Move ``offset`` working days from ``day``; 0 means "the next working day from day".

        ``add_working_days(start, -2)`` is "two working days before the start date".
        """
        current = self.next_working_day(day) if offset >= 0 else self.previous_working_day(day)
        step = 1 if offset >= 0 else -1
        remaining = abs(offset)
        while remaining:
            current += timedelta(days=step)
            if self.is_working_day(current):
                remaining -= 1
        return current

    def working_days_between(self, start: date, end: date) -> int:
        """Working days in ``(start, end]`` (0 when ``end <= start``)."""
        count, day = 0, start
        while day < end:
            day += timedelta(days=1)
            if self.is_working_day(day):
                count += 1
        return count


def at_tehran(day: date, hour: int = 9, minute: int = 0) -> datetime:
    """A wall-clock time in Tehran on ``day``, as an aware UTC datetime for storage."""
    return datetime.combine(day, time(hour, minute), TEHRAN).astimezone(UTC)


def tehran_today(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(TEHRAN).date()


def outside_quiet_hours(moment: datetime, start_hour: int = 22, end_hour: int = 8) -> datetime:
    """Delay a non-urgent message that would fall into quiet hours to the next morning."""
    local = moment.astimezone(TEHRAN)
    if local.hour >= start_hour:
        local = datetime.combine(local.date() + timedelta(days=1), time(end_hour), TEHRAN)
    elif local.hour < end_hour:
        local = datetime.combine(local.date(), time(end_hour), TEHRAN)
    return local.astimezone(UTC)
