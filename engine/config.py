"""Simulation parameters.

Every tunable number in the engine lives here (no magic numbers elsewhere).
Parameters are added as each module is built. Engine functions take a `SimConfig` argument.
"""

from dataclasses import dataclass
from datetime import date, time
from pathlib import Path


@dataclass(frozen=True)
class SimConfig:
    """Parameters for one simulation run."""

    # --- Time ---
    # Local time zone for days, plan time and display (timestamps are UTC internally).
    timezone: str = "Europe/London"
    # Length of one settlement slot (Agile prices are half-hourly).
    slot_minutes: int = 30
    # Day D is planned on day D-1 at this local time (Octopus publishes day D prices ~16:00).
    # No forecast issued after this moment may be used for planning.
    plan_time_local: time = time(16, 30)

    # --- Simulation period (local dates, inclusive) ---
    warmup_start_date: date = date(2025, 3, 3)
    sim_start_date: date = date(2025, 4, 1)
    sim_end_date: date = date(2025, 4, 30)

    # --- Weather forecasts ---
    # Open-Meteo Previous Runs leads tried for day-ahead forecasts, freshest first.
    forecast_lead_days: tuple[int, ...] = (1, 2)

    # --- Octopus prices ---
    octopus_base_url: str = "https://api.octopus.energy/v1"
    # Distribution region letter in tariff codes (C = London).
    octopus_region: str = "C"
    # Home Agile products: code starts with this prefix and has no business marker.
    octopus_agile_prefix: str = "AGILE-"
    octopus_business_marker: str = "-BB-"
    # Max page size accepted by the Octopus API.
    octopus_page_size: int = 1500

    # --- I/O ---
    cache_dir: Path = Path("data/cache")
    http_timeout_s: float = 30.0
