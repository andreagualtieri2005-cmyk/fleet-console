"""Battery dispatch optimiser (MILP, PuLP + HiGHS).

One function for day-ahead plans, intraday re-plans and hindsight: any number of slots, any
starting state of charge. Minimises the energy bill for given prices, load and solar.

Per slot (all kWh): charge, discharge, soc (end of slot), grid import, grid export, curtailed solar.
- Energy balance: solar - curtailed + import + discharge = load + charge + export
- SoC: soc[t] = soc[t-1] + charge * eta_c - discharge / eta_d, within [soc_min, capacity]
- Power limits on charge/discharge; export limit; import limit (supply fuse)
- End rule: soc at the end >= `soc_end_min_kwh` (the start-of-day SoC capped at a reference level,
  see `Battery.end_soc_floor_kwh`, so a plan can't win by emptying the battery)
- Binaries: no import and export in the same slot (matters when prices go negative); no charge and
  discharge in the same slot (a real battery can't, and with negative prices the LP would do it to
  waste energy for profit)
The battery may export energy it charged from the grid (arbitrage), as Agile Outgoing allows.
"""

import time
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pulp

from engine.battery import Battery, efficiencies
from engine.config import SimConfig

MINUTES_PER_HOUR = 60.0
PENCE_PER_POUND = 100.0
# Allowed numerical slack when checking inputs against limits.
TOLERANCE_KWH = 1e-6

PLAN_COLUMNS = [
    "charge_kwh",
    "discharge_kwh",
    "soc_kwh",
    "import_kwh",
    "export_kwh",
    "curtailed_kwh",
]


@dataclass(frozen=True)
class Plan:
    """Optimiser result: per-slot decisions and the bill they imply."""

    slots: pd.DataFrame  # PLAN_COLUMNS, one row per slot (soc_kwh = end of slot)
    bill_gbp: float  # import cost - export revenue (excludes wear cost)
    solve_time_s: float


def _as_array(values: Sequence[float] | pd.Series | np.ndarray) -> np.ndarray:
    return np.asarray(values, dtype=float)


def optimise(
    import_price_p_per_kwh: Sequence[float] | pd.Series,
    export_price_p_per_kwh: Sequence[float] | pd.Series,
    load_kwh: Sequence[float] | pd.Series,
    solar_kwh: Sequence[float] | pd.Series,
    battery: Battery,
    soc_start_kwh: float,
    soc_end_min_kwh: float,
    config: SimConfig,
) -> Plan:
    """Cheapest battery schedule over the given slots.

    All inputs have one value per slot. If `load_kwh` is a Series its index labels the result.
    Raises ValueError for inconsistent inputs or if no feasible schedule exists.
    """
    p_imp, p_exp = _as_array(import_price_p_per_kwh), _as_array(export_price_p_per_kwh)
    load, solar = _as_array(load_kwh), _as_array(solar_kwh)
    n = len(load)
    if n == 0 or not len(p_imp) == len(p_exp) == len(solar) == n:
        raise ValueError("Inputs must be non-empty and the same length")
    if (load < 0).any() or (solar < 0).any():
        raise ValueError("Load and solar must be non-negative")

    soc_min, capacity = battery.soc_min_kwh(config), battery.capacity_kwh
    if not soc_min - TOLERANCE_KWH <= soc_start_kwh <= capacity + TOLERANCE_KWH:
        raise ValueError(f"Starting SoC {soc_start_kwh} outside [{soc_min}, {capacity}]")

    slot_h = config.slot_minutes / MINUTES_PER_HOUR
    max_flow = battery.max_energy_per_slot_kwh(config)
    max_import, max_export = config.import_limit_kw * slot_h, config.export_limit_kw * slot_h
    eta_c, eta_d = efficiencies(config)
    slots = range(n)

    model = pulp.LpProblem("battery_dispatch", pulp.LpMinimize)

    def variables(name: str, low: float, up: Sequence[float] | float) -> list[pulp.LpVariable]:
        ups = up if isinstance(up, np.ndarray) else [up] * n
        return [model.add_variable(f"{name}_{t}", low, float(ups[t])) for t in slots]

    def binaries(name: str) -> list[pulp.LpVariable]:
        return [model.add_variable(f"{name}_{t}", cat="Binary") for t in slots]

    charge = variables("charge", 0.0, max_flow)
    discharge = variables("discharge", 0.0, max_flow)
    soc = variables("soc", soc_min, capacity)
    grid_in = variables("import", 0.0, max_import)
    grid_out = variables("export", 0.0, max_export)
    curtail = variables("curtail", 0.0, solar)
    importing = binaries("importing")
    charging = binaries("charging")

    model += pulp.lpSum(
        grid_in[t] * p_imp[t] - grid_out[t] * p_exp[t] + discharge[t] * config.wear_cost_p_per_kwh
        for t in slots
    )
    for t in slots:
        previous = soc_start_kwh if t == 0 else soc[t - 1]
        model += solar[t] - curtail[t] + grid_in[t] + discharge[t] == (
            load[t] + charge[t] + grid_out[t]
        )
        model += soc[t] == previous + charge[t] * eta_c - discharge[t] * (1 / eta_d)
        model += grid_in[t] <= max_import * importing[t]
        model += grid_out[t] <= max_export * (1 - importing[t])
        model += charge[t] <= max_flow * charging[t]
        model += discharge[t] <= max_flow * (1 - charging[t])
    model += soc[-1] >= soc_end_min_kwh

    started = time.perf_counter()
    stats = model.solve(
        pulp.HiGHS(msg=False, timeLimit=config.solver_time_limit_s, threads=config.solver_threads)
    )
    solve_time_s = time.perf_counter() - started
    if stats.status != pulp.LpSolveStatus.Optimal:
        raise ValueError(f"Optimiser status: {stats.status.name}")

    columns = [charge, discharge, soc, grid_in, grid_out, curtail]
    values = {
        name: [max(v.value() or 0.0, 0.0) for v in var]
        for name, var in zip(PLAN_COLUMNS, columns, strict=True)
    }
    index = load_kwh.index if isinstance(load_kwh, pd.Series) else pd.RangeIndex(n)
    result = pd.DataFrame(values, index=index)
    bill_p = float((result["import_kwh"] * p_imp - result["export_kwh"] * p_exp).sum())
    return Plan(result, bill_p / PENCE_PER_POUND, solve_time_s)
