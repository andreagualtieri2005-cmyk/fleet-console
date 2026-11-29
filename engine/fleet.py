"""Seeded fleet generator: homes with an LCL household, a battery and (sometimes) solar."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.battery import Battery
from engine.config import SimConfig


@dataclass(frozen=True)
class Home:
    """One simulated home."""

    home_id: str
    household_id: str  # Low Carbon London household providing the consumption
    battery: Battery
    solar_kwp: float  # 0 = no solar


def generate_fleet(households: Sequence[str], config: SimConfig) -> list[Home]:
    """`fleet_homes` homes with distinct households; same seed and households = same fleet."""
    n = config.fleet_homes
    if not 1 <= n <= len(households):
        raise ValueError(f"fleet_homes must be between 1 and {len(households)}, got {n}")
    rng = np.random.default_rng(config.fleet_seed)
    chosen = rng.choice(sorted(households), size=n, replace=False)
    capacity = rng.uniform(*config.battery_capacity_kwh_range, size=n)
    power = rng.uniform(*config.battery_power_kw_range, size=n)
    has_solar = rng.random(n) < config.solar_share
    kwp = rng.uniform(*config.solar_kwp_range, size=n)

    digits = config.fleet_size_decimals
    width = len(str(n))
    return [
        Home(
            home_id=f"H{i + 1:0{width}d}",
            household_id=str(chosen[i]),
            battery=Battery(round(float(capacity[i]), digits), round(float(power[i]), digits)),
            solar_kwp=round(float(kwp[i]), digits) if has_solar[i] else 0.0,
        )
        for i in range(n)
    ]


def fleet_frame(fleet: Sequence[Home]) -> pd.DataFrame:
    """One row per home, for outputs and summaries."""
    return pd.DataFrame(
        {
            "home_id": [h.home_id for h in fleet],
            "household_id": [h.household_id for h in fleet],
            "battery_capacity_kwh": [h.battery.capacity_kwh for h in fleet],
            "battery_power_kw": [h.battery.power_kw for h in fleet],
            "solar_kwp": [h.solar_kwp for h in fleet],
        }
    )
