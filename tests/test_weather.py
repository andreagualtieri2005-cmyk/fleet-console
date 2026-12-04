"""Open-Meteo client against saved real responses (no live calls)."""

from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest
from conftest import FakeOpenMeteo

from engine.config import SimConfig
from engine.data.weather import get_actual_irradiance, get_day_ahead_irradiance

FAR_FUTURE = datetime(2100, 1, 1, tzinfo=UTC)
APRIL_1 = date(2025, 4, 1)


@pytest.fixture
def config(tmp_path: Path) -> SimConfig:
    return SimConfig(cache_dir=tmp_path / "cache")


def hourly(fake: FakeOpenMeteo, url: str, variable: str) -> pd.Series:
    data = fake.data[url][1]
    return pd.Series(data[variable], index=pd.to_datetime(data["time"], utc=True), dtype=float)


def ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def test_actual_slots_take_the_mean_of_their_hour(
    fake_open_meteo: FakeOpenMeteo, config: SimConfig
) -> None:
    weather = get_actual_irradiance(APRIL_1, APRIL_1, config, fake_open_meteo, FAR_FUTURE)
    assert len(weather) == 48
    assert weather.index[0] == ts("2025-03-31 23:00")  # local midnight BST
    radiation = hourly(fake_open_meteo, config.openmeteo_archive_url, "shortwave_radiation")
    # Slots 11:00 and 11:30 UTC fall in the hour labelled 12:00 (mean over 11:00-12:00).
    noon = radiation[ts("2025-04-01 12:00")]
    assert noon > 0
    assert weather[ts("2025-04-01 11:00")] == noon
    assert weather[ts("2025-04-01 11:30")] == noon


def test_half_hourly_conversion_keeps_energy(
    fake_open_meteo: FakeOpenMeteo, config: SimConfig
) -> None:
    weather = get_actual_irradiance(APRIL_1, APRIL_1, config, fake_open_meteo, FAR_FUTURE)
    radiation = hourly(fake_open_meteo, config.openmeteo_archive_url, "shortwave_radiation")
    # Local 1 Apr = hours labelled 00:00-23:00 UTC on 1 Apr (covering 31 Mar 23:00 - 1 Apr 23:00).
    day_hours = radiation[ts("2025-04-01 00:00") : ts("2025-04-01 23:00")]
    assert weather.sum() * 0.5 == pytest.approx(day_hours.sum())


def test_clock_change_day_and_month_boundary(
    fake_open_meteo: FakeOpenMeteo, config: SimConfig
) -> None:
    start, end = date(2025, 3, 30), date(2025, 4, 2)
    actual = get_actual_irradiance(start, end, config, fake_open_meteo, FAR_FUTURE)
    forecast = get_day_ahead_irradiance(start, end, config, fake_open_meteo, FAR_FUTURE)
    assert len(actual) == len(forecast) == 46 + 3 * 48
    assert actual.notna().all() and forecast.notna().all()
    assert {start for _, start in fake_open_meteo.calls} == {"2025-03-01", "2025-04-01"}


def test_day_ahead_switches_to_day2_after_plan_time(
    fake_open_meteo: FakeOpenMeteo, config: SimConfig
) -> None:
    # 1 Apr is planned at 16:30 BST on 31 Mar = 15:30 UTC. The hour labelled T comes from a day1
    # run started T - 24 h and published 8 h later: labels up to 07:00 UTC on 1 Apr use day1,
    # later labels use day2.
    forecast = get_day_ahead_irradiance(APRIL_1, APRIL_1, config, fake_open_meteo, FAR_FUTURE)
    url = config.openmeteo_previous_runs_url
    day1 = hourly(fake_open_meteo, url, "shortwave_radiation_previous_day1")
    day2 = hourly(fake_open_meteo, url, "shortwave_radiation_previous_day2")
    assert forecast[ts("2025-04-01 05:00")] == day1[ts("2025-04-01 06:00")]
    assert forecast[ts("2025-04-01 06:30")] == day1[ts("2025-04-01 07:00")]
    assert forecast[ts("2025-04-01 07:00")] == day2[ts("2025-04-01 08:00")]
    assert forecast[ts("2025-04-01 12:00")] == day2[ts("2025-04-01 13:00")]
    assert day1[ts("2025-04-01 17:00")] != day2[ts("2025-04-01 17:00")]  # the choice matters


def test_complete_month_is_cached(fake_open_meteo: FakeOpenMeteo, config: SimConfig) -> None:
    first = get_actual_irradiance(APRIL_1, APRIL_1, config, fake_open_meteo, FAR_FUTURE)
    assert (config.cache_dir / "open-meteo" / "archive" / "ecmwf_ifs" / "2025-04.json").exists()
    second_fake = FakeOpenMeteo()
    second = get_actual_irradiance(APRIL_1, APRIL_1, config, second_fake, FAR_FUTURE)
    assert second_fake.calls == []
    pd.testing.assert_series_equal(first, second)


def test_recent_month_is_not_cached(fake_open_meteo: FakeOpenMeteo, config: SimConfig) -> None:
    # April ended on 1 May; within `openmeteo_cache_after_days` the archive may still change.
    get_actual_irradiance(
        APRIL_1, APRIL_1, config, fake_open_meteo, now=datetime(2025, 5, 3, tzinfo=UTC)
    )
    assert not (config.cache_dir / "open-meteo" / "archive" / "ecmwf_ifs" / "2025-04.json").exists()


def test_missing_value_raises(fake_open_meteo: FakeOpenMeteo, config: SimConfig) -> None:
    fake_open_meteo.data[config.openmeteo_archive_url][1]["shortwave_radiation"][80] = None
    with pytest.raises(ValueError, match="missing"):
        get_actual_irradiance(APRIL_1, APRIL_1, config, fake_open_meteo, FAR_FUTURE)


def test_strict_cutoff_without_day2_raises(
    fake_open_meteo: FakeOpenMeteo, config: SimConfig
) -> None:
    with pytest.raises(ValueError, match="No forecast lead"):
        get_day_ahead_irradiance(
            APRIL_1, APRIL_1, replace(config, forecast_lead_days=(1,)), fake_open_meteo, FAR_FUTURE
        )
