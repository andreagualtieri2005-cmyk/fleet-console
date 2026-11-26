"""Day-ahead forecast selection: no forecast used for planning is issued after the plan time."""

from datetime import UTC, date, datetime, time, timedelta

import pytest

from engine.clock import local_day_hours_utc, plan_time_utc
from engine.config import SimConfig
from engine.data.weather import (
    day_ahead_lead_days,
    forecast_issue_time_utc,
    select_day_ahead,
)

CONFIG = SimConfig()

APRIL_2025 = [date(2025, 4, 1) + timedelta(days=i) for i in range(30)]
EDGE_DAYS = [
    date(2025, 1, 15),  # winter (GMT)
    date(2025, 3, 30),  # clocks go forward: 23-hour day
    date(2025, 3, 31),  # planned on the clock-change day
    date(2025, 10, 26),  # clocks go back: 25-hour day
]


def test_plan_time_utc_bst_and_gmt() -> None:
    # 1 Apr 2025 is planned on 31 Mar at 16:30 BST = 15:30 UTC.
    assert plan_time_utc(date(2025, 4, 1), CONFIG) == datetime(2025, 3, 31, 15, 30, tzinfo=UTC)
    # 15 Jan 2025 is planned on 14 Jan at 16:30 GMT = 16:30 UTC.
    assert plan_time_utc(date(2025, 1, 15), CONFIG) == datetime(2025, 1, 14, 16, 30, tzinfo=UTC)


def test_local_day_lengths() -> None:
    assert len(local_day_hours_utc(date(2025, 4, 1), CONFIG)) == 24
    assert len(local_day_hours_utc(date(2025, 3, 30), CONFIG)) == 23
    assert len(local_day_hours_utc(date(2025, 10, 26), CONFIG)) == 25


@pytest.mark.parametrize("day", APRIL_2025 + EDGE_DAYS)
def test_no_forecast_issued_after_plan_time(day: date) -> None:
    plan_utc = plan_time_utc(day, CONFIG)
    for target in local_day_hours_utc(day, CONFIG):
        lead = day_ahead_lead_days(target, day, CONFIG)
        assert forecast_issue_time_utc(target, lead) <= plan_utc
        # Freshest allowed: a shorter lead would have been issued after the plan time.
        if lead > 1:
            assert forecast_issue_time_utc(target, lead - 1) > plan_utc


def test_cutoff_split_on_a_bst_day() -> None:
    # Plan at 15:30 UTC on 31 Mar: hours before 15:30 UTC on 1 Apr use day1, later hours use day2.
    day = date(2025, 4, 1)
    cutoff = datetime(2025, 4, 1, 15, 30, tzinfo=UTC)
    for t in local_day_hours_utc(day, CONFIG):
        assert day_ahead_lead_days(t, day, CONFIG) == (1 if t <= cutoff else 2)


def test_plan_time_is_configurable() -> None:
    day = date(2025, 4, 1)
    target = datetime(2025, 4, 1, 17, tzinfo=UTC)  # 18:00 BST
    assert day_ahead_lead_days(target, day, CONFIG) == 2
    late = SimConfig(plan_time_local=time(19, 0))  # plan at 18:00 UTC on 31 Mar
    assert day_ahead_lead_days(target, day, late) == 1


def test_no_valid_lead_raises() -> None:
    only_day1 = SimConfig(forecast_lead_days=(1,))
    with pytest.raises(ValueError):
        day_ahead_lead_days(datetime(2025, 4, 1, 20, tzinfo=UTC), date(2025, 4, 1), only_day1)


def test_select_day_ahead_picks_values_by_lead() -> None:
    day = date(2025, 4, 1)
    targets = local_day_hours_utc(day, CONFIG)
    values = {1: [1.0] * len(targets), 2: [2.0] * len(targets)}
    selected = select_day_ahead(targets, values, day, CONFIG)
    expected = [float(day_ahead_lead_days(t, day, CONFIG)) for t in targets]
    assert selected == expected
