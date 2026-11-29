"""Household consumption: actual load on any simulation day, and the day-ahead load forecast.

Actual load for day d = the LCL household's consumption on `map_to_lcl_date(d)`, aligned by local
clock time (a 07:00 kettle stays at 07:00). On clock-change days a repeated hour reuses the first
occurrence's values, and a missing hour is skipped; if the target day has an hour the LCL day lacks,
the previous slot's value is reused.

Forecast (v0 rule): per slot, the mean actual load at the same local time on the same weekday over
the previous `forecast_window_weeks` weeks. It only reads days at least a week before the target,
all complete by the plan time. Warm-up therefore needs consumption only, which exists for any date.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from engine.clock import slots_utc
from engine.config import SimConfig
from engine.data.date_mapping import map_to_lcl_date
from engine.data.lcl import load_consumption

ClockKey = tuple[str, int]  # (local "HH:MM", occurrence: 1 for the repeated hour in October)


@dataclass(frozen=True)
class ConsumptionData:
    """Complete half-hourly LCL-year consumption for a set of households."""

    households: tuple[str, ...]
    values_kwh: np.ndarray  # shape (households, slots in the LCL year), UTC order
    year_start_utc: datetime

    @classmethod
    def from_frame(cls, frame: pd.DataFrame, config: SimConfig) -> "ConsumptionData":
        """Build from long format (household_id, start_utc, energy_kwh)."""
        wide = frame.pivot(index="household_id", columns="start_utc", values="energy_kwh")
        start = datetime(config.lcl_year, 1, 1, tzinfo=ZoneInfo("UTC"))
        expected = pd.date_range(
            start,
            datetime(config.lcl_year + 1, 1, 1, tzinfo=ZoneInfo("UTC")),
            freq=f"{config.slot_minutes}min",
            inclusive="left",
        )
        if not wide.columns.equals(expected) or wide.isna().any().any():
            raise ValueError(
                "Consumption must cover every slot of the LCL year for every household"
            )
        return cls(tuple(wide.index), wide.to_numpy(dtype=float), start)

    @classmethod
    def load(cls, config: SimConfig) -> "ConsumptionData":
        """The processed LCL subset (run `python -m engine.data.lcl` first)."""
        return cls.from_frame(load_consumption(config), config)


def clock_keys(day: date, config: SimConfig) -> list[ClockKey]:
    """Local clock time and occurrence of each slot of `day`."""
    tz = ZoneInfo(config.timezone)
    seen: dict[str, int] = {}
    keys = []
    for slot in slots_utc(day, day, config):
        wall = slot.astimezone(tz).strftime("%H:%M")
        keys.append((wall, seen.get(wall, 0)))
        seen[wall] = seen.get(wall, 0) + 1
    return keys


def aligned_positions(
    target_day: date, lcl_day: date, data: ConsumptionData, config: SimConfig
) -> np.ndarray:
    """Index into the LCL year for each slot of `target_day`, by local clock time on `lcl_day`."""
    step = timedelta(minutes=config.slot_minutes)
    source = {
        key: int((slot - data.year_start_utc) / step)
        for key, slot in zip(
            clock_keys(lcl_day, config), slots_utc(lcl_day, lcl_day, config), strict=True
        )
    }
    positions: list[int] = []
    for wall, occurrence in clock_keys(target_day, config):
        if (wall, occurrence) in source:
            positions.append(source[(wall, occurrence)])
        elif (wall, 0) in source:  # repeated hour on the target day: reuse the first occurrence
            positions.append(source[(wall, 0)])
        else:  # hour missing on the LCL day (its clocks went forward): reuse the previous slot
            positions.append(positions[-1])
    return np.array(positions)


def _frame(values: np.ndarray, day: date, data: ConsumptionData, config: SimConfig) -> pd.DataFrame:
    index = pd.DatetimeIndex(slots_utc(day, day, config), name="start_utc")
    return pd.DataFrame(values.T, index=index, columns=list(data.households))


def actual_load_kwh(data: ConsumptionData, day: date, config: SimConfig) -> pd.DataFrame:
    """Actual load per slot (rows, UTC) and household (columns) on simulation day `day`."""
    positions = aligned_positions(day, map_to_lcl_date(day, config), data, config)
    return _frame(data.values_kwh[:, positions], day, data, config)


def history_days(day: date, config: SimConfig) -> list[date]:
    """Same weekday in each of the previous `forecast_window_weeks` weeks, most recent first."""
    if config.forecast_window_weeks < 1:
        raise ValueError("forecast_window_weeks must be at least 1")
    return [day - timedelta(weeks=k) for k in range(1, config.forecast_window_weeks + 1)]


def warmup_start(config: SimConfig) -> date:
    """First day of consumption history needed by the forecast for `sim_start_date`."""
    return config.sim_start_date - timedelta(weeks=config.forecast_window_weeks)


def same_weekday_mean(data: ConsumptionData, day: date, config: SimConfig) -> pd.DataFrame:
    """v0 forecast: mean load at the same local time on the same weekday over previous weeks."""
    positions = np.stack(
        [
            aligned_positions(day, map_to_lcl_date(past, config), data, config)
            for past in history_days(day, config)
        ]
    )  # (weeks, slots)
    return _frame(data.values_kwh[:, positions].mean(axis=1), day, data, config)


# A load forecaster returns forecast load per slot (rows) and household (columns) for one day.
LoadForecaster = Callable[[ConsumptionData, date, SimConfig], pd.DataFrame]
FORECASTERS: dict[str, LoadForecaster] = {"same_weekday_mean": same_weekday_mean}


def forecast_load_kwh(data: ConsumptionData, day: date, config: SimConfig) -> pd.DataFrame:
    """Day-ahead load forecast with the configured method (`load_forecast_method`)."""
    return FORECASTERS[config.load_forecast_method](data, day, config)
