"""Execution: the plan meets actual load and solar.

A policy turns a day-ahead plan into what actually happened, slot by slot. `follow_plan` (v0
baseline): the battery does the planned charge/discharge and the planned solar curtailment (capped
at actual solar); the grid absorbs any mismatch between forecast and actual load and solar.

Limits that the actual flows could break are handled in this order:
- SoC limits: charge/discharge is clipped so SoC stays within [soc_min, capacity].
- Export limit: surplus above it first reduces battery discharge (keeping the energy stored), then
  curtails solar.
- Import limit: excess import first reduces battery charging; if load alone exceeds it, the inputs
  are physically impossible and a ValueError is raised.
"""

from collections.abc import Callable, Sequence

import numpy as np
import pandas as pd

from engine.battery import Battery, efficiencies
from engine.config import SimConfig
from engine.optimise import MINUTES_PER_HOUR, PLAN_COLUMNS, Plan

# (plan, actual load, actual solar, battery, starting SoC, config) -> executed slots (PLAN_COLUMNS)
ExecutionPolicy = Callable[
    [Plan, Sequence[float], Sequence[float], Battery, float, SimConfig], pd.DataFrame
]


def follow_plan(
    plan: Plan,
    load_kwh: Sequence[float] | pd.Series,
    solar_kwh: Sequence[float] | pd.Series,
    battery: Battery,
    soc_start_kwh: float,
    config: SimConfig,
) -> pd.DataFrame:
    """Do the planned charge/discharge against actual load and solar; the grid absorbs the rest."""
    load, solar = np.asarray(load_kwh, dtype=float), np.asarray(solar_kwh, dtype=float)
    if not len(load) == len(solar) == len(plan.slots):
        raise ValueError("Actual load and solar must have one value per planned slot")

    slot_h = config.slot_minutes / MINUTES_PER_HOUR
    max_import, max_export = config.import_limit_kw * slot_h, config.export_limit_kw * slot_h
    eta_c, eta_d = efficiencies(config)
    soc_min, capacity = battery.soc_min_kwh(config), battery.capacity_kwh

    rows = []
    soc = soc_start_kwh
    planned = plan.slots[["charge_kwh", "discharge_kwh", "curtailed_kwh"]].to_numpy()
    for t, (charge, discharge, planned_curtail) in enumerate(planned):
        charge = min(charge, max((capacity - soc) / eta_c, 0.0))
        discharge = min(discharge, max((soc - soc_min) * eta_d, 0.0))
        # Planned curtailment (e.g. panels off to import more at negative prices), capped at actual.
        curtailed = min(planned_curtail, solar[t])
        solar_used = solar[t] - curtailed

        net = load[t] + charge - solar_used - discharge  # > 0: import needed, < 0: surplus
        if net > max_import:
            charge = max(charge - (net - max_import), 0.0)
            net = load[t] + charge - solar_used - discharge
            if net > max_import:
                raise ValueError(f"Slot {t}: load exceeds the import limit")

        grid_in, grid_out = max(net, 0.0), 0.0
        if net < 0:
            excess = -net - max_export
            if excess > 0:
                cut = min(discharge, excess)
                discharge -= cut
                curtailed += min(excess - cut, solar_used)
            grid_out = -net - max(excess, 0.0)

        soc = soc + charge * eta_c - discharge / eta_d
        rows.append((charge, discharge, soc, grid_in, grid_out, curtailed))

    return pd.DataFrame(rows, columns=PLAN_COLUMNS, index=plan.slots.index)


POLICIES: dict[str, ExecutionPolicy] = {"follow_plan": follow_plan}


def execute(
    plan: Plan,
    load_kwh: Sequence[float] | pd.Series,
    solar_kwh: Sequence[float] | pd.Series,
    battery: Battery,
    soc_start_kwh: float,
    config: SimConfig,
) -> pd.DataFrame:
    """Execute with the configured policy (`execution_policy`)."""
    return POLICIES[config.execution_policy](
        plan, load_kwh, solar_kwh, battery, soc_start_kwh, config
    )
