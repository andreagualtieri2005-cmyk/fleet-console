"""Solar generation from irradiance (physics formula, no ML).

Simplification: horizontal irradiance, no panel tilt or orientation (see docs/decisions.md).
"""

import numpy as np
import pandas as pd

from engine.config import SimConfig

WATTS_PER_KW = 1000.0
MINUTES_PER_HOUR = 60.0


def solar_kwh[T: (float, np.ndarray, pd.Series)](
    irradiance_w_per_m2: T, kwp: float, config: SimConfig
) -> T:
    """Energy per slot (kWh) from a `kwp` array given mean irradiance (W/m2) in that slot.

    `kWp x (irradiance / 1000) x performance_ratio x slot_hours`: 1 kWp is rated at 1000 W/m2.
    """
    slot_hours = config.slot_minutes / MINUTES_PER_HOUR
    return kwp * (irradiance_w_per_m2 / WATTS_PER_KW) * config.performance_ratio * slot_hours
