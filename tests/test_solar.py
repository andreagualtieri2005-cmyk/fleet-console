"""Solar formula sanity checks."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from engine.config import SimConfig
from engine.solar import solar_kwh

CONFIG = SimConfig()


def test_no_sun_no_energy() -> None:
    assert solar_kwh(0.0, 4.0, CONFIG) == 0.0


def test_rated_irradiance_one_kwp_half_hour() -> None:
    # 1 kWp at 1000 W/m2 for 0.5 h with performance ratio 0.8 -> 0.4 kWh.
    assert solar_kwh(1000.0, 1.0, CONFIG) == pytest.approx(0.4)


def test_linear_in_size_and_performance_ratio() -> None:
    assert solar_kwh(500.0, 4.0, CONFIG) == pytest.approx(4 * solar_kwh(500.0, 1.0, CONFIG))
    perfect = replace(CONFIG, performance_ratio=1.0)
    assert solar_kwh(1000.0, 1.0, perfect) == pytest.approx(0.5)


def test_series_keeps_index() -> None:
    irradiance = pd.Series(
        [0.0, 200.0, 800.0], index=pd.date_range("2025-04-01", periods=3, freq="30min")
    )
    out = solar_kwh(irradiance, 3.0, CONFIG)
    assert out.index.equals(irradiance.index)
    np.testing.assert_allclose(out.to_numpy(), [0.0, 0.24, 0.96])
