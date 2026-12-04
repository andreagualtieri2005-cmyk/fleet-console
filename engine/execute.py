"""Execution: the plan meets actual load and solar.

A policy turns the day-ahead plan into what actually happened, slot by slot. Every policy executes
a slot with the same rules (`execute_slot`):
- the battery does the requested charge/discharge and solar curtailment (curtailment capped at
  actual solar);
- SoC limits clip charge/discharge;
- the grid absorbs any mismatch between forecast and actual load and solar;
- surplus above the export limit first reduces battery discharge (keeping the energy stored), then
  curtails solar; import above the import limit first reduces charging, and load alone above it
  raises ValueError.

Policies:
- `follow_plan` (v0 baseline): execute the day-ahead plan as made.
- `replan` (MPC): every `replan_every_slots` slots, re-optimise the rest of the day from the actual
  SoC, then execute until the next re-plan point. New information = the actual load and solar of
  finished slots: with `intraday_correction` the remaining forecasts are shifted by the last
  finished slot's error, fading per slot. Without it, re-planning reproduces the day-ahead plan
  (same inputs, same SoC), which a test checks.
"""

import math
import time
from collections.abc import Callable

import numpy as np
import pandas as pd

from engine.battery import Battery, efficiencies
from engine.config import SimConfig
from engine.inputs import DayInputs
from engine.intraday import correct_forecast
from engine.optimise import PLAN_COLUMNS, Plan, optimise

# (day-ahead plan, day inputs, battery, actual starting SoC, config) -> executed slots
# (PLAN_COLUMNS; attrs "solves" and "solve_time_s" count re-plans; `replan` also sets "replans":
# (first slot, planned charge/discharge kWh from that slot to the end) for each re-plan).
ExecutionPolicy = Callable[[Plan, DayInputs, Battery, float, SimConfig], pd.DataFrame]


def execute_slot(
    charge: float,
    discharge: float,
    curtail: float,
    load: float,
    solar: float,
    soc: float,
    battery: Battery,
    config: SimConfig,
) -> tuple[float, float, float, float, float, float]:
    """One slot against actuals: (charge, discharge, soc_end, import, export, curtailed)."""
    slot_h = config.slot_hours
    max_import, max_export = config.import_limit_kw * slot_h, config.export_limit_kw * slot_h
    eta_c, eta_d = efficiencies(config)

    charge = min(charge, max((battery.capacity_kwh - soc) / eta_c, 0.0))
    discharge = min(discharge, max((soc - battery.soc_min_kwh(config)) * eta_d, 0.0))
    curtailed = min(curtail, solar)
    solar_used = solar - curtailed

    net = load + charge - solar_used - discharge  # > 0: import needed, < 0: surplus
    if net > max_import:
        charge = max(charge - (net - max_import), 0.0)
        net = load + charge - solar_used - discharge
        if net > max_import:
            raise ValueError("Load exceeds the import limit")

    grid_in, grid_out = max(net, 0.0), 0.0
    if net < 0:
        excess = -net - max_export
        if excess > 0:
            cut = min(discharge, excess)
            discharge -= cut
            curtailed += min(excess - cut, solar_used)
        grid_out = -net - max(excess, 0.0)

    soc_end = soc + charge * eta_c - discharge / eta_d
    return charge, discharge, soc_end, grid_in, grid_out, curtailed


def _frame(rows: list[tuple], index: pd.Index, solves: int, solve_time_s: float) -> pd.DataFrame:
    executed = pd.DataFrame(rows, columns=PLAN_COLUMNS, index=index)
    executed.attrs.update(solves=solves, solve_time_s=solve_time_s)
    return executed


def follow_plan(
    plan: Plan, inputs: DayInputs, battery: Battery, soc_start_kwh: float, config: SimConfig
) -> pd.DataFrame:
    """Execute the day-ahead plan as made."""
    if len(plan.slots) != len(inputs):
        raise ValueError("The plan must have one row per slot of the day")
    load, solar = inputs.load_actual_kwh.to_numpy(), inputs.solar_actual_kwh.to_numpy()
    requests = plan.slots[["charge_kwh", "discharge_kwh", "curtailed_kwh"]].to_numpy()
    rows, soc = [], soc_start_kwh
    for t, (charge, discharge, curtail) in enumerate(requests):
        row = execute_slot(charge, discharge, curtail, load[t], solar[t], soc, battery, config)
        soc = row[2]
        rows.append(row)
    return _frame(rows, plan.slots.index, 0, 0.0)


def reachable_soc_kwh(soc: float, slots_left: int, battery: Battery, config: SimConfig) -> float:
    """Highest SoC the battery can reach in `slots_left` slots of full-power charging."""
    eta_c, _ = efficiencies(config)
    gain = slots_left * battery.max_energy_per_slot_kwh(config) * eta_c
    return min(soc + gain, battery.capacity_kwh)


def replan(
    plan: Plan, inputs: DayInputs, battery: Battery, soc_start_kwh: float, config: SimConfig
) -> pd.DataFrame:
    """Re-optimise the rest of the day every `replan_every_slots` slots from the actual SoC.

    The end-of-day rule (`Battery.end_soc_floor_kwh`) is relaxed to what is still reachable.
    """
    every = config.replan_every_slots
    if every < 1:
        raise ValueError("replan_every_slots must be at least 1")
    n = len(inputs)
    imp, exp = inputs.import_price_p_per_kwh.to_numpy(), inputs.export_price_p_per_kwh.to_numpy()
    load_fc, solar_fc = inputs.load_forecast_kwh.to_numpy(), inputs.solar_forecast_kwh.to_numpy()
    load, solar = inputs.load_actual_kwh.to_numpy(), inputs.solar_actual_kwh.to_numpy()
    correct = config.intraday_correction
    if correct and None in (config.intraday_load_error_decay, config.intraday_solar_error_decay):
        raise ValueError("intraday correction needs both error decays (estimate them first)")

    end_floor = battery.end_soc_floor_kwh(soc_start_kwh, config)
    rows, soc, solve_time = [], soc_start_kwh, 0.0
    replans: list[tuple[int, np.ndarray]] = []
    for k in range(0, n, every):
        load_tail, solar_tail = load_fc[k:], solar_fc[k:]
        if correct and k > 0:  # actuals known only for finished slots (< k)
            load_tail = correct_forecast(
                load_tail, load[k - 1] - load_fc[k - 1], config.intraday_load_error_decay
            )
            solar_tail = correct_forecast(
                solar_tail, solar[k - 1] - solar_fc[k - 1], config.intraday_solar_error_decay,
                keep_zeros=True,
            )  # fmt: skip
        soc_end_min = min(end_floor, reachable_soc_kwh(soc, n - k, battery, config))
        started = time.perf_counter()
        sub = optimise(imp[k:], exp[k:], load_tail, solar_tail, battery, soc, soc_end_min, config)
        solve_time += time.perf_counter() - started
        requests = sub.slots[["charge_kwh", "discharge_kwh", "curtailed_kwh"]].to_numpy()
        replans.append((k, requests[:, :2]))
        for t in range(k, min(k + every, n)):
            charge, discharge, curtail = requests[t - k]
            row = execute_slot(charge, discharge, curtail, load[t], solar[t], soc, battery, config)
            soc = row[2]
            rows.append(row)
    executed = _frame(rows, plan.slots.index, math.ceil(n / every), solve_time)
    executed.attrs["replans"] = tuple(replans)
    return executed


POLICIES: dict[str, ExecutionPolicy] = {"follow_plan": follow_plan, "replan": replan}


def execute(
    plan: Plan, inputs: DayInputs, battery: Battery, soc_start_kwh: float, config: SimConfig
) -> pd.DataFrame:
    """Execute with the configured policy (`execution_policy`)."""
    return POLICIES[config.execution_policy](plan, inputs, battery, soc_start_kwh, config)
