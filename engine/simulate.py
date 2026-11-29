"""One home, one day: plan on forecasts, execute on actuals, hindsight, no battery, score."""

from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

from engine.battery import Battery
from engine.config import SimConfig
from engine.execute import execute
from engine.optimise import optimise
from engine.score import bill_gbp, no_battery_flows, soc_adjustment_gbp


@dataclass(frozen=True)
class DayInputs:
    """Everything known about one home's day. All series share the day's slot index (UTC)."""

    import_price_p_per_kwh: pd.Series
    export_price_p_per_kwh: pd.Series
    load_forecast_kwh: pd.Series
    load_actual_kwh: pd.Series
    solar_forecast_kwh: pd.Series
    solar_actual_kwh: pd.Series

    def __post_init__(self) -> None:
        index = self.import_price_p_per_kwh.index
        for name, series in vars(self).items():
            if not series.index.equals(index):
                raise ValueError(f"{name} is not on the same slot index as the prices")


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
) -> DayResult:
    """Run the daily loop for one home. The end-of-day rule keeps SoC >= `soc_start_kwh`."""
    imp, exp = inputs.import_price_p_per_kwh, inputs.export_price_p_per_kwh
    load, solar = inputs.load_actual_kwh, inputs.solar_actual_kwh

    plan = optimise(
        imp,
        exp,
        inputs.load_forecast_kwh,
        inputs.solar_forecast_kwh,
        battery,
        soc_start_kwh,
        soc_start_kwh,
        config,
    )
    executed = execute(plan, load, solar, battery, soc_start_kwh, config)
    hindsight = optimise(imp, exp, load, solar, battery, soc_start_kwh, soc_start_kwh, config)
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
        "kwh_charged": float(executed["charge_kwh"].sum()),
        "kwh_discharged": float(executed["discharge_kwh"].sum()),
        "kwh_exported": float(executed["export_kwh"].sum()),
        "kwh_curtailed": float(executed["curtailed_kwh"].sum()),
        "soc_start_kwh": soc_start_kwh,
        "soc_end_kwh": soc_end,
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
