"""Intraday error persistence: AR(1) estimate and forecast correction."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from test_run import synthetic_consumption

from engine.config import SimConfig
from engine.intraday import (
    ar1_coefficient,
    correct_forecast,
    estimate_load_decay,
    estimate_solar_decay,
)

CONFIG = SimConfig()
MAX_DECAY = CONFIG.intraday_max_error_decay


def ar1_rows(decay: float, rows: int, length: int, seed: int = 0) -> list[np.ndarray]:
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(rows):
        e = np.zeros(length)
        for t in range(1, length):
            e[t] = decay * e[t - 1] + rng.normal()
        out.append(e)
    return out


@pytest.mark.parametrize("decay", [0.3, 0.7, 0.9])
def test_ar1_recovers_true_coefficient(decay: float) -> None:
    assert ar1_coefficient(ar1_rows(decay, 400, 48), MAX_DECAY) == pytest.approx(decay, abs=0.03)


def test_ar1_pairs_stay_within_rows_and_skip_nans() -> None:
    # Two rows that would correlate strongly only across the boundary.
    assert ar1_coefficient([np.array([0.0, 0.0, 5.0]), np.array([5.0, 0.0, 0.0])], MAX_DECAY) == 0.0
    assert ar1_coefficient([np.array([1.0, np.nan, 1.0, 1.0])], MAX_DECAY) == pytest.approx(
        1.0 * MAX_DECAY
    )
    assert ar1_coefficient([np.array([1.0, -1.0, 1.0, -1.0])], MAX_DECAY) == 0.0  # clipped at 0
    assert ar1_coefficient([np.zeros(5)], MAX_DECAY) == 0.0


def test_correct_forecast_fades_and_clips() -> None:
    tail = np.array([1.0, 1.0, 1.0, 0.0])
    out = correct_forecast(tail, last_error=0.5, decay=0.5)
    np.testing.assert_allclose(out, [1.25, 1.125, 1.0625, 0.03125])
    np.testing.assert_allclose(correct_forecast(tail, -4.0, 0.5), [0.0, 0.0, 0.5, 0.0])
    # Solar: no phantom generation where the forecast is zero (after sunset).
    assert correct_forecast(tail, 0.5, 0.5, keep_zeros=True)[-1] == 0.0
    np.testing.assert_allclose(correct_forecast(tail, 0.5, 0.0), tail)


def test_estimate_load_decay_on_synthetic_consumption() -> None:
    data = synthetic_consumption(CONFIG)
    days = [date(2025, 3, 4) + timedelta(days=i) for i in range(7)]
    decay = estimate_load_decay(data, days, CONFIG)
    assert 0.0 <= decay <= MAX_DECAY


def test_estimate_solar_decay_uses_only_listed_daylight_days() -> None:
    index = pd.date_range("2025-03-04", periods=4 * 48, freq="30min", tz="UTC")
    hour = index.hour.to_numpy()
    daylight = (hour >= 7) & (hour < 17)
    rng = np.random.default_rng(1)
    rows = ar1_rows(0.8, 4, 48, seed=2)
    error = np.concatenate(rows) * daylight
    forecast = pd.Series(np.where(daylight, 300.0, 0.0), index=index)
    actual = forecast - error
    days = [date(2025, 3, 4) + timedelta(days=i) for i in range(4)]
    decay = estimate_solar_decay(actual, forecast, days, CONFIG)
    assert 0.5 < decay < 0.95
    assert estimate_solar_decay(actual, forecast, [date(2025, 1, 1)], CONFIG) == 0.0
    assert rng is not None
