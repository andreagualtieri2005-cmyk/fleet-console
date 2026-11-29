"""Home battery parameters."""

import math
from dataclasses import dataclass

from engine.config import SimConfig

MINUTES_PER_HOUR = 60.0


@dataclass(frozen=True)
class Battery:
    """A home battery: usable capacity and maximum charge/discharge power."""

    capacity_kwh: float
    power_kw: float

    def soc_min_kwh(self, config: SimConfig) -> float:
        """Lowest allowed state of charge."""
        return config.soc_min_share * self.capacity_kwh

    def max_energy_per_slot_kwh(self, config: SimConfig) -> float:
        """Most energy the battery can charge or discharge in one slot."""
        return self.power_kw * config.slot_minutes / MINUTES_PER_HOUR


def efficiencies(config: SimConfig) -> tuple[float, float]:
    """(eta_charge, eta_discharge): round-trip efficiency split evenly between the two."""
    eta = math.sqrt(config.round_trip_efficiency)
    return eta, eta
