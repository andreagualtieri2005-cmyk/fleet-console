"""Actual load and the same-weekday forecast, on synthetic data that encodes slot positions."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from engine.clock import slots_utc
from engine.config import SimConfig
from engine.consumption import (
    ConsumptionData,
    actual_load_kwh,
    aligned_positions,
    clock_keys,
    forecast_load_kwh,
    history_days,
    same_weekday_mean,
    warmup_start,
)
from engine.data.date_mapping import map_to_lcl_date

CONFIG = SimConfig()
YEAR_START = datetime(2013, 1, 1, tzinfo=UTC)
OFFSET = 100_000.0  # home B = position + OFFSET, so the two homes are distinguishable


@pytest.fixture(scope="module")
def data() -> ConsumptionData:
    """Two homes whose value in each slot is that slot's position in 2013."""
    slots = pd.date_range("2013-01-01", "2014-01-01", freq="30min", tz="UTC", inclusive="left")
    positions = np.arange(len(slots), dtype=float)
    frame = pd.concat(
        [
            pd.DataFrame({"household_id": "A", "start_utc": slots, "energy_kwh": positions}),
            pd.DataFrame(
                {"household_id": "B", "start_utc": slots, "energy_kwh": positions + OFFSET}
            ),
        ]
    )
    return ConsumptionData.from_frame(frame, CONFIG)


def lcl_positions(lcl_day: date) -> list[int]:
    return [
        int((s - YEAR_START) / timedelta(minutes=30)) for s in slots_utc(lcl_day, lcl_day, CONFIG)
    ]


def test_actual_load_reads_the_mapped_lcl_day(data: ConsumptionData) -> None:
    day = date(2025, 4, 1)
    load = actual_load_kwh(data, day, CONFIG)
    assert load.index.equals(pd.DatetimeIndex(slots_utc(day, day, CONFIG)))
    assert list(load.columns) == ["A", "B"]
    assert load["A"].tolist() == lcl_positions(date(2013, 4, 2))
    assert (load["B"] - load["A"] == OFFSET).all()


def test_clock_change_day_maps_onto_2013_clock_change_day(data: ConsumptionData) -> None:
    load = actual_load_kwh(data, date(2025, 3, 30), CONFIG)
    assert len(load) == 46
    assert load["A"].tolist() == lcl_positions(date(2013, 3, 31))


def test_missing_hour_on_lcl_day_reuses_previous_slot(data: ConsumptionData) -> None:
    # Target Sun 6 Apr 2025 (48 slots) read from Sun 31 Mar 2013 (46: 01:00-01:59 never happened).
    positions = aligned_positions(date(2025, 4, 6), date(2013, 3, 31), data, CONFIG)
    keys = clock_keys(date(2025, 4, 6), CONFIG)
    by_wall = dict(zip([w for w, _ in keys], positions, strict=True))
    assert len(positions) == 48
    assert by_wall["01:00"] == by_wall["01:30"] == by_wall["00:30"]
    # 02:00 BST on 31 Mar 2013 = 01:00 UTC = position 89*48 + 2.
    assert by_wall["02:00"] == 89 * 48 + 2


def test_repeated_hour_on_target_day_reuses_first_occurrence(data: ConsumptionData) -> None:
    # Target Sun 26 Oct 2025 (50 slots) read from Sun 20 Oct 2013 (48).
    positions = aligned_positions(date(2025, 10, 26), date(2013, 10, 20), data, CONFIG)
    keys = clock_keys(date(2025, 10, 26), CONFIG)
    lookup = dict(zip(keys, positions, strict=True))
    assert len(positions) == 50
    assert lookup[("01:00", 1)] == lookup[("01:00", 0)]
    assert lookup[("01:30", 1)] == lookup[("01:30", 0)]


@pytest.mark.parametrize("weeks", [1, 2, 4, 8])
def test_forecast_is_mean_of_previous_same_weekdays(data: ConsumptionData, weeks: int) -> None:
    config = replace(CONFIG, forecast_window_weeks=weeks)
    day = date(2025, 4, 29)
    expected = np.mean(
        [
            lcl_positions(map_to_lcl_date(day - timedelta(weeks=k), config))
            for k in range(1, weeks + 1)
        ],
        axis=0,
    )
    forecast = same_weekday_mean(data, day, config)
    np.testing.assert_allclose(forecast["A"].to_numpy(), expected)
    np.testing.assert_allclose(forecast["B"].to_numpy(), expected + OFFSET)


def test_forecast_never_reads_the_target_day_or_later(data: ConsumptionData) -> None:
    day = date(2025, 4, 15)
    before = same_weekday_mean(data, day, CONFIG)
    values = data.values_kwh.copy()
    for future in [day + timedelta(days=k) for k in range(0, 15)]:
        lcl = map_to_lcl_date(future, CONFIG)
        values[:, lcl_positions(lcl)] = np.nan
    blinded = replace(data, values_kwh=values)
    after = same_weekday_mean(blinded, day, CONFIG)
    assert after.notna().all().all()
    pd.testing.assert_frame_equal(before, after)


def test_forecast_dispatches_on_config(data: ConsumptionData) -> None:
    day = date(2025, 4, 8)
    pd.testing.assert_frame_equal(
        forecast_load_kwh(data, day, CONFIG), same_weekday_mean(data, day, CONFIG)
    )


def test_history_and_warmup() -> None:
    assert history_days(date(2025, 4, 1), CONFIG) == [
        date(2025, 3, 25),
        date(2025, 3, 18),
        date(2025, 3, 11),
        date(2025, 3, 4),
    ]
    april = replace(CONFIG, sim_start_date=date(2025, 4, 1))
    assert warmup_start(april) == date(2025, 3, 4)
    assert warmup_start(replace(april, forecast_window_weeks=8)) == date(2025, 2, 4)
    assert warmup_start(replace(april, sim_start_date=date(2025, 1, 1))) == date(2024, 12, 4)
    with pytest.raises(ValueError):
        history_days(date(2025, 4, 1), replace(CONFIG, forecast_window_weeks=0))


def test_incomplete_data_is_rejected() -> None:
    slots = pd.date_range("2013-01-01", periods=10, freq="30min", tz="UTC")
    frame = pd.DataFrame({"household_id": "A", "start_utc": slots, "energy_kwh": 1.0})
    with pytest.raises(ValueError, match="every slot"):
        ConsumptionData.from_frame(frame, CONFIG)
