"""Mapping simulation dates onto 2013: same weekday, closest (circular) day of year."""

from datetime import date, timedelta

import pytest

from engine.config import SimConfig
from engine.data.date_mapping import map_to_lcl_date

CONFIG = SimConfig()
ALL_DAYS = [date(2024, 1, 1) + timedelta(days=i) for i in range(3 * 366)]  # 2024-2026


def circular_distance(mapped: date, day: date) -> int:
    anchor = date(2013, day.month, 28 if (day.month, day.day) == (2, 29) else day.day)
    diff = abs((mapped - anchor).days)
    return min(diff, 365 - diff)


@pytest.mark.parametrize("day", ALL_DAYS[::7] + ALL_DAYS[1::11])
def test_same_weekday_in_lcl_year(day: date) -> None:
    mapped = map_to_lcl_date(day, CONFIG)
    assert mapped.year == 2013
    assert mapped.weekday() == day.weekday()


def test_closest_day_of_year_for_every_day() -> None:
    for day in ALL_DAYS:
        # Same-weekday dates are 7 apart, except across the year end (up to 8): at most 4 away.
        assert circular_distance(map_to_lcl_date(day, CONFIG), day) <= 4, day


def test_nearby_days_never_share_an_lcl_day() -> None:
    # A forecast over the previous 8 weeks must never see its target day's own data.
    for day in ALL_DAYS:
        window = [map_to_lcl_date(day - timedelta(weeks=k), CONFIG) for k in range(9)]
        assert len(set(window)) == 9, day


def test_known_examples() -> None:
    # Tue 1 Apr 2025 -> Tue 2 Apr 2013 (1 Apr 2013 was a Monday).
    assert map_to_lcl_date(date(2025, 4, 1), CONFIG) == date(2013, 4, 2)
    # Wed 1 Jan 2025 -> Wed 2 Jan 2013.
    assert map_to_lcl_date(date(2025, 1, 1), CONFIG) == date(2013, 1, 2)
    # Wed 24 Dec 2025 -> Wed 25 Dec 2013; Wed 31 Dec 2025 wraps to Wed 2 Jan 2013.
    assert map_to_lcl_date(date(2025, 12, 24), CONFIG) == date(2013, 12, 25)
    assert map_to_lcl_date(date(2025, 12, 31), CONFIG) == date(2013, 1, 2)
    # Leap day: Thu 29 Feb 2024 -> Thu 28 Feb 2013.
    assert map_to_lcl_date(date(2024, 2, 29), CONFIG) == date(2013, 2, 28)
    # 2025 clock-change Sundays land on 2013's clock-change Sundays.
    assert map_to_lcl_date(date(2025, 3, 30), CONFIG) == date(2013, 3, 31)
    assert map_to_lcl_date(date(2025, 10, 26), CONFIG) == date(2013, 10, 27)
