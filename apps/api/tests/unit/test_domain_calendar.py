from datetime import UTC, date, datetime

from hypothesis import given
from hypothesis import strategies as st

from pazira_api.domain.calendar import (
    FRIDAY,
    WorkCalendar,
    at_tehran,
    outside_quiet_hours,
    tehran_today,
)

NOWRUZ = date(2027, 3, 21)  # 1 Farvardin 1406, a Sunday
CAL = WorkCalendar.of([NOWRUZ, date(2027, 3, 22)])


def test_friday_and_holidays_are_not_working_days() -> None:
    assert date(2026, 10, 23).weekday() == FRIDAY
    assert not CAL.is_working_day(date(2026, 10, 23))
    assert not CAL.is_working_day(NOWRUZ)
    assert CAL.is_working_day(date(2026, 10, 24))  # Saturday is a working day in Iran


def test_next_and_previous_working_day() -> None:
    assert CAL.next_working_day(date(2026, 10, 23)) == date(2026, 10, 24)
    assert CAL.previous_working_day(date(2026, 10, 23)) == date(2026, 10, 22)
    assert CAL.next_working_day(NOWRUZ) == date(2027, 3, 23)
    assert CAL.next_working_day(date(2026, 10, 24)) == date(2026, 10, 24)


def test_add_working_days_skips_weekends_and_holidays() -> None:
    thursday = date(2026, 10, 22)
    assert CAL.add_working_days(thursday, 1) == date(2026, 10, 24)
    assert CAL.add_working_days(thursday, 0) == thursday
    assert CAL.add_working_days(date(2026, 10, 24), -1) == thursday
    assert CAL.add_working_days(date(2027, 3, 20), 1) == date(2027, 3, 23)


def test_working_days_between() -> None:
    assert CAL.working_days_between(date(2026, 10, 22), date(2026, 10, 25)) == 2
    assert CAL.working_days_between(date(2026, 10, 25), date(2026, 10, 22)) == 0


@given(st.dates(min_value=date(2025, 1, 1), max_value=date(2030, 1, 1)), st.integers(-30, 30))
def test_offsets_always_land_on_working_days(day: date, offset: int) -> None:
    moved = CAL.add_working_days(day, offset)
    assert CAL.is_working_day(moved)
    assert (moved >= day) if offset >= 0 else (moved < day)


def test_tehran_wall_clock_and_today() -> None:
    assert at_tehran(date(2026, 10, 24), 9) == datetime(2026, 10, 24, 5, 30, tzinfo=UTC)
    assert tehran_today(datetime(2026, 10, 23, 21, 0, tzinfo=UTC)) == date(2026, 10, 24)


def test_quiet_hours_move_messages_to_the_morning() -> None:
    late = datetime(2026, 10, 24, 19, 0, tzinfo=UTC)  # 22:30 in Tehran
    early = datetime(2026, 10, 24, 1, 0, tzinfo=UTC)  # 04:30 in Tehran
    noon = datetime(2026, 10, 24, 9, 0, tzinfo=UTC)
    assert outside_quiet_hours(late) == datetime(2026, 10, 25, 4, 30, tzinfo=UTC)
    assert outside_quiet_hours(early) == datetime(2026, 10, 24, 4, 30, tzinfo=UTC)
    assert outside_quiet_hours(noon) == noon
