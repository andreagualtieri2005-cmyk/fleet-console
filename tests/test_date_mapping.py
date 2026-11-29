"""Mapping simulation dates onto 2013: same weekday, closest day of year, stays in 2013."""

from datetime import date, timedelta

import pytest

from engine.config import SimConfig
from engine.data.date_mapping import map_to_lcl_date

CONFIG = SimConfig()
ALL_DAYS = [date(2024, 1, 1) + timedelta(days=i) for i in range(3 * 366)]  # 2024-2026


@pytest.mark.parametrize("day", ALL_DAYS[::7] + ALL_DAYS[1::11])
def test_same_weekday_in_lcl_year(day: date) -> None:
    mapped = map_to_lcl_date(day, CONFIG)
    assert mapped.year == 2013
    assert mapped.weekday() == day.weekday()


def test_closest_day_of_year_for_every_day() -> None:
    for day in ALL_DAYS:
        mapped = map_to_lcl_date(day, CONFIG)
        anchor = date(2013, day.month, 28 if (day.month, day.day) == (2, 29) else day.day)
        distance = abs((mapped - anchor).days)
        # Within 3 days, except at the year edges where we must go the other way (up to 6).
        edge = anchor < date(2013, 1, 4) or anchor > date(2013, 12, 28)
        assert distance <= (6 if edge else 3), day


def test_known_examples() -> None:
    # Tue 1 Apr 2025 -> Tue 2 Apr 2013 (1 Apr 2013 was a Monday).
    assert map_to_lcl_date(date(2025, 4, 1), CONFIG) == date(2013, 4, 2)
    # Wed 1 Jan 2025 -> Wed 2 Jan 2013 (stays in January).
    assert map_to_lcl_date(date(2025, 1, 1), CONFIG) == date(2013, 1, 2)
    # Wed 31 Dec 2025 -> Wed 25 Dec 2013: Wed 1 Jan 2014 is outside 2013, so go back a week.
    assert map_to_lcl_date(date(2025, 12, 31), CONFIG) == date(2013, 12, 25)
    # Leap day: Thu 29 Feb 2024 -> Thu 28 Feb 2013.
    assert map_to_lcl_date(date(2024, 2, 29), CONFIG) == date(2013, 2, 28)
