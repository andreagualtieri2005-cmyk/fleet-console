"""Cleaning rules for household consumption."""

import numpy as np
import pandas as pd
import pytest

from engine.config import SimConfig
from engine.data.lcl_clean import fill_gaps, gap_lengths, mark_invalid

CONFIG = SimConfig()
SLOTS_PER_WEEK = 7 * 48


def series(values: list[float], start: str = "2013-01-01") -> pd.Series:
    index = pd.date_range(start, periods=len(values), freq="30min", tz="UTC")
    return pd.Series(values, index=index, dtype=float)


def test_mark_invalid() -> None:
    s = series([0.2, -0.1, 11.0, 10.0, np.nan])
    out = mark_invalid(s, CONFIG)
    assert out.isna().tolist() == [False, True, True, False, True]


def test_gap_lengths() -> None:
    s = series([1, np.nan, 1, np.nan, np.nan, np.nan, 1])
    assert gap_lengths(s).tolist() == [0, 1, 0, 3, 3, 3, 0]


def test_short_gap_is_interpolated() -> None:
    s = series([1.0, np.nan, np.nan, 4.0])
    assert fill_gaps(s, CONFIG).tolist() == [1.0, 2.0, 3.0, 4.0]


def test_long_gap_uses_same_slot_a_week_earlier() -> None:
    week1 = list(np.arange(SLOTS_PER_WEEK, dtype=float))
    week2 = [100.0] * SLOTS_PER_WEEK
    week2[10:15] = [np.nan] * 5  # 5-slot gap: too long to interpolate
    out = fill_gaps(series(week1 + week2), CONFIG)
    assert out.iloc[SLOTS_PER_WEEK + 10 : SLOTS_PER_WEEK + 15].tolist() == week1[10:15]


def test_long_gap_at_start_uses_week_later() -> None:
    week1 = [1.0] * SLOTS_PER_WEEK
    week1[0:4] = [np.nan] * 4
    week2 = [float(i) for i in range(SLOTS_PER_WEEK)]
    out = fill_gaps(series(week1 + week2), CONFIG)
    assert out.iloc[0:4].tolist() == week2[0:4]


def test_unfillable_raises() -> None:
    with pytest.raises(ValueError):
        fill_gaps(series([np.nan] * 10), CONFIG)
