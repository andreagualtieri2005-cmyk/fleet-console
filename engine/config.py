"""Simulation parameters.

Every tunable number in the engine lives here (no magic numbers elsewhere).
Parameters are added as each module is built. Engine functions take a `SimConfig` argument.
"""

from dataclasses import dataclass
from datetime import time


@dataclass(frozen=True)
class SimConfig:
    """Parameters for one simulation run."""

    # Local time zone for days, plan time and display (timestamps are UTC internally).
    timezone: str = "Europe/London"
    # Day D is planned on day D-1 at this local time (Octopus publishes day D prices ~16:00).
    # No forecast issued after this moment may be used for planning.
    plan_time_local: time = time(16, 30)
    # Open-Meteo Previous Runs leads tried for day-ahead forecasts, freshest first.
    forecast_lead_days: tuple[int, ...] = (1, 2)
