"""Cleaning rules for one household's half-hourly consumption (pure functions)."""

import pandas as pd

from engine.config import SimConfig

WEEK = pd.Timedelta(days=7)


def mark_invalid(energy_kwh: pd.Series, config: SimConfig) -> pd.Series:
    """Negative readings and readings above `lcl_max_kwh_per_slot` become missing."""
    bad = (energy_kwh < 0) | (energy_kwh > config.lcl_max_kwh_per_slot)
    return energy_kwh.mask(bad)


def gap_lengths(energy_kwh: pd.Series) -> pd.Series:
    """For each slot, the length of the run of missing values it belongs to (0 if present)."""
    missing = energy_kwh.isna()
    run_id = (missing != missing.shift()).cumsum()
    lengths = missing.groupby(run_id).transform("sum")
    return lengths.where(missing, 0).astype(int)


def fill_gaps(energy_kwh: pd.Series, config: SimConfig) -> pd.Series:
    """Fill missing values on a complete, regular slot index.

    Gaps of up to `lcl_interpolate_max_slots` are interpolated linearly. Longer gaps take the value
    of the same slot one week earlier (or one week later if earlier is missing too), repeated until
    nothing changes. Raises ValueError if anything is still missing.
    """
    lengths = gap_lengths(energy_kwh)
    interpolated = energy_kwh.interpolate(limit_area="inside")
    short = (lengths > 0) & (lengths <= config.lcl_interpolate_max_slots)
    filled = energy_kwh.where(~short, interpolated)

    while filled.isna().any():
        before = int(filled.isna().sum())
        week_earlier = filled.reindex(filled.index - WEEK).set_axis(filled.index)
        week_later = filled.reindex(filled.index + WEEK).set_axis(filled.index)
        filled = filled.fillna(week_earlier).fillna(week_later)
        if int(filled.isna().sum()) == before:
            raise ValueError(f"{before} slots could not be filled")
    return filled
