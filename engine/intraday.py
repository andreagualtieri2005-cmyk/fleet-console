"""Intraday forecast correction for re-planning (simple error persistence, no ML).

At a re-plan point, the forecast error of the slot just finished carries over to the coming slots,
fading with distance: corrected[h] = forecast[h] + decay^(h+1) x last_error (h = 0 is the next
slot). The decay per slot is the AR(1) coefficient of forecast errors, measured on warm-up days
before the simulation starts (no look-ahead).
"""

from collections.abc import Sequence
from datetime import date

import numpy as np
import pandas as pd

from engine.config import SimConfig
from engine.consumption import ConsumptionData, actual_load_kwh, forecast_load_kwh


def ar1_coefficient(errors: Sequence[np.ndarray], max_decay: float) -> float:
    """Least-squares AR(1) slope e[t+1] ~ decay x e[t], pairs taken within each row only.

    Rows are independent series (one home-day each); NaNs skipped; clipped to [0, `max_decay`].
    """
    num, den = 0.0, 0.0
    for row in errors:
        row = np.asarray(row, dtype=float)
        x, y = row[:-1], row[1:]
        ok = ~(np.isnan(x) | np.isnan(y))
        num += float(np.dot(x[ok], y[ok]))
        den += float(np.dot(x[ok], x[ok]))
    if den == 0:
        return 0.0
    return float(np.clip(num / den, 0.0, max_decay))


def correct_forecast(
    forecast_tail: np.ndarray,
    last_error: float,
    decay: float,
    keep_zeros: bool = False,
) -> np.ndarray:
    """Shift the remaining forecast by the last observed error, fading per slot; never negative.

    `keep_zeros`: slots forecast as exactly zero stay zero (no phantom solar after sunset).
    """
    fade = decay ** np.arange(1, len(forecast_tail) + 1)
    corrected = np.clip(forecast_tail + fade * last_error, 0.0, None)
    if keep_zeros:
        corrected[forecast_tail == 0] = 0.0
    return corrected


def estimate_load_decay(data: ConsumptionData, days: Sequence[date], config: SimConfig) -> float:
    """AR(1) coefficient of half-hourly load forecast errors over `days`, pooled over homes."""
    rows = []
    for day in days:
        error = forecast_load_kwh(data, day, config) - actual_load_kwh(data, day, config)
        rows.extend(error.to_numpy().T)  # one row per home-day
    return ar1_coefficient(rows, config.intraday_max_error_decay)


def estimate_solar_decay(
    irradiance_actual: pd.Series, irradiance_forecast: pd.Series, days: Sequence[date],
    config: SimConfig,
) -> float:  # fmt: skip
    """AR(1) coefficient of irradiance forecast errors over daylight slots of `days`."""
    error = (irradiance_forecast - irradiance_actual).where(
        (irradiance_forecast > 0) | (irradiance_actual > 0)
    )
    local_dates = error.index.tz_convert(config.timezone).date
    wanted = set(days)
    rows = [group.to_numpy() for day, group in error.groupby(local_dates) if day in wanted]
    return ar1_coefficient(rows, config.intraday_max_error_decay)
