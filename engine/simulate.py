"""One home, one day: plan on forecasts, execute on actuals, hindsight, no battery, score."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import pandas as pd

from engine.battery import Battery, efficiencies
from engine.clock import plan_time_utc
from engine.config import SimConfig
from engine.execute import execute
from engine.inputs import DayInputs
from engine.optimise import Plan, optimise
from engine.score import bill_gbp, no_battery_flows, soc_adjustment_gbp, soc_value_p_per_kwh


def expected_soc_at_next_plan(
    day: date, plan: Plan, executed: pd.DataFrame, soc_start_kwh: float, battery: Battery,
    config: SimConfig,
) -> float:  # fmt: skip
    """End-of-day SoC as known when tomorrow is planned (today at `plan_time_local`).

    Actual SoC at the plan time, plus the charge/discharge still intended for the slots to come:
    the latest plan made by the plan time (the day-ahead plan, or under `replan` the last re-plan
    starting at or before it). Only what happens after the plan time is unknown. Without a UTC slot
    index (plain test inputs) it falls back to the plan's end SoC.
    """
    if not isinstance(executed.index, pd.DatetimeIndex):
        return float(plan.slots["soc_kwh"].iloc[-1])
    plan_time = plan_time_utc(day + timedelta(days=1), config)
    finished = executed.index + timedelta(minutes=config.slot_minutes) <= plan_time
    cut = int(finished.sum())  # finished slots are the first `cut`
    soc_now = float(executed["soc_kwh"].iloc[cut - 1]) if cut else soc_start_kwh
    start, intended = 0, plan.slots[["charge_kwh", "discharge_kwh"]].to_numpy()
    for first, planned in executed.attrs.get("replans", ()):
        if first <= cut:
            start, intended = first, planned
    rest = intended[cut - start :]
    eta_c, eta_d = efficiencies(config)
    delta = float((rest[:, 0] * eta_c - rest[:, 1] / eta_d).sum())
    return min(max(soc_now + delta, battery.soc_min_kwh(config)), battery.capacity_kwh)


@dataclass(frozen=True)
class DayResult:
    """Daily score row, half-hourly detail and the battery level carried to the next day."""

    summary: dict[str, Any]
    slots: pd.DataFrame
    soc_end_kwh: float


def simulate_day(
    day: date,
    home_id: str,
    inputs: DayInputs,
    battery: Battery,
    soc_start_kwh: float,
    config: SimConfig,
    plan_soc_kwh: float | None = None,
) -> DayResult:
    """Run the daily loop for one home.

    `soc_start_kwh` is the actual SoC at the start of the day; `plan_soc_kwh` the SoC expected at
    plan time (day D-1, 16:30: see `expected_soc_at_next_plan`), which the day-ahead plan starts
    from (defaults to the actual).
    End-of-day rule: SoC at the end >= the SoC the day (or plan) started from, capped at the
    reference level (`Battery.end_soc_floor_kwh`).
    """
    plan_soc = soc_start_kwh if plan_soc_kwh is None else plan_soc_kwh
    imp, exp = inputs.import_price_p_per_kwh, inputs.export_price_p_per_kwh
    load, solar = inputs.load_actual_kwh, inputs.solar_actual_kwh

    plan = optimise(
        imp,
        exp,
        inputs.load_forecast_kwh,
        inputs.solar_forecast_kwh,
        battery,
        plan_soc,
        battery.end_soc_floor_kwh(plan_soc, config),
        config,
    )
    executed = execute(plan, inputs, battery, soc_start_kwh, config)
    end_floor = battery.end_soc_floor_kwh(soc_start_kwh, config)
    hindsight = optimise(imp, exp, load, solar, battery, soc_start_kwh, end_floor, config)
    no_battery = no_battery_flows(load, solar, config)

    bill_no_battery = bill_gbp(no_battery["import_kwh"], no_battery["export_kwh"], imp, exp)
    bill_executed = bill_gbp(executed["import_kwh"], executed["export_kwh"], imp, exp)
    soc_end = float(executed["soc_kwh"].iloc[-1])
    adjustment = soc_adjustment_gbp(soc_end, float(hindsight.slots["soc_kwh"].iloc[-1]), imp)
    bill_plan = bill_executed - adjustment

    summary = {
        "date": day,
        "home_id": home_id,
        "bill_no_battery_gbp": bill_no_battery,
        "bill_plan_gbp": bill_plan,
        "bill_hindsight_gbp": hindsight.bill_gbp,
        "saving_gbp": bill_no_battery - bill_plan,
        "regret_gbp": bill_plan - hindsight.bill_gbp,
        "bill_plan_unadjusted_gbp": bill_executed,
        "soc_adjustment_gbp": adjustment,
        "soc_value_p_per_kwh": soc_value_p_per_kwh(imp),
        "kwh_charged": float(executed["charge_kwh"].sum()),
        "kwh_discharged": float(executed["discharge_kwh"].sum()),
        "kwh_exported": float(executed["export_kwh"].sum()),
        "kwh_curtailed": float(executed["curtailed_kwh"].sum()),
        "soc_start_kwh": soc_start_kwh,
        "soc_end_kwh": soc_end,
        "planned_soc_end_kwh": float(plan.slots["soc_kwh"].iloc[-1]),
        "expected_soc_end_kwh": expected_soc_at_next_plan(
            day, plan, executed, soc_start_kwh, battery, config
        ),
        "replan_solves": executed.attrs.get("solves", 0),
        "replan_solve_s": executed.attrs.get("solve_time_s", 0.0),
        "plan_solve_s": plan.solve_time_s,
        "hindsight_solve_s": hindsight.solve_time_s,
    }
    slots = pd.DataFrame(
        {
            "import_price_p_per_kwh": imp,
            "export_price_p_per_kwh": exp,
            "load_forecast_kwh": inputs.load_forecast_kwh,
            "load_actual_kwh": load,
            "solar_forecast_kwh": inputs.solar_forecast_kwh,
            "solar_actual_kwh": solar,
            "planned_soc_kwh": plan.slots["soc_kwh"],
            **executed.to_dict("series"),
            "hindsight_soc_kwh": hindsight.slots["soc_kwh"],
        }
    ).assign(date=day, home_id=home_id)
    return DayResult(summary, slots, soc_end)
