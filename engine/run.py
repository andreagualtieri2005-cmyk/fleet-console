"""Run the fleet over a date range and write results.

    python -m engine.run --start 2025-04-01 --end 2025-04-30 --homes 20 --seed 42 \
        --policy follow_plan --window 4

Writes `outputs/<run_id>/`: fleet, daily (one row per home per day) and slots (half-hourly detail)
as parquet, plus the config and summary as JSON. Prints fleet totals of the three bills, saving,
regret, and regret as a share of the potential saving.
"""

import argparse
import json
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from engine.config import SimConfig
from engine.consumption import ConsumptionData, actual_load_kwh, forecast_load_kwh
from engine.data.http import GetJson, make_http_get_json
from engine.data.octopus import get_prices
from engine.data.weather import get_actual_weather, get_day_ahead_irradiance
from engine.fleet import Home, fleet_frame, generate_fleet
from engine.simulate import DayInputs, simulate_day
from engine.solar import solar_kwh

BILLS = ["bill_no_battery_gbp", "bill_plan_gbp", "bill_hindsight_gbp", "saving_gbp", "regret_gbp"]


@dataclass(frozen=True)
class RunInputs:
    """Real data for the whole period, shared by every home."""

    prices: pd.DataFrame  # import/export price per slot (UTC index)
    irradiance_actual_w_per_m2: pd.Series
    irradiance_forecast_w_per_m2: pd.Series
    consumption: ConsumptionData


@dataclass(frozen=True)
class RunResult:
    fleet: pd.DataFrame
    daily: pd.DataFrame
    slots: pd.DataFrame
    runtime_s: float


def load_inputs(
    config: SimConfig, get_json: GetJson, consumption: ConsumptionData | None = None
) -> RunInputs:
    """Prices and weather for the simulation period, plus the processed consumption subset."""
    start, end = config.sim_start_date, config.sim_end_date
    return RunInputs(
        prices=get_prices(start, end, config, get_json),
        irradiance_actual_w_per_m2=get_actual_weather(start, end, config, get_json)[
            "irradiance_w_per_m2"
        ],
        irradiance_forecast_w_per_m2=get_day_ahead_irradiance(start, end, config, get_json),
        consumption=consumption or ConsumptionData.load(config),
    )


def _on_slots(series: pd.Series | pd.DataFrame, index: pd.DatetimeIndex, name: str):
    aligned = series.reindex(index)
    if aligned.isna().to_numpy().any():
        raise ValueError(f"{name} is missing slots between {index[0]} and {index[-1]}")
    return aligned


def run_simulation(inputs: RunInputs, fleet: Sequence[Home], config: SimConfig) -> RunResult:
    """Every home, every day from `sim_start_date` to `sim_end_date`; SoC carries over days."""
    started = time.perf_counter()
    soc = {h.home_id: config.soc_start_share * h.battery.capacity_kwh for h in fleet}
    summaries, slots = [], []
    day = config.sim_start_date
    while day <= config.sim_end_date:
        load_actual = actual_load_kwh(inputs.consumption, day, config)
        load_forecast = forecast_load_kwh(inputs.consumption, day, config)
        index = load_actual.index
        prices = _on_slots(inputs.prices, index, "prices")
        irr_actual = _on_slots(inputs.irradiance_actual_w_per_m2, index, "actual irradiance")
        irr_forecast = _on_slots(inputs.irradiance_forecast_w_per_m2, index, "forecast irradiance")
        for home in fleet:
            day_inputs = DayInputs(
                prices["import_price_p_per_kwh"],
                prices["export_price_p_per_kwh"],
                load_forecast[home.household_id].rename(None),
                load_actual[home.household_id].rename(None),
                solar_kwh(irr_forecast, home.solar_kwp, config).rename(None),
                solar_kwh(irr_actual, home.solar_kwp, config).rename(None),
            )
            result = simulate_day(
                day, home.home_id, day_inputs, home.battery, soc[home.home_id], config
            )
            soc[home.home_id] = result.soc_end_kwh
            summaries.append(result.summary)
            slots.append(result.slots)
        day += timedelta(days=1)
    return RunResult(
        fleet=fleet_frame(fleet),
        daily=pd.DataFrame(summaries),
        slots=pd.concat(slots),
        runtime_s=time.perf_counter() - started,
    )


def summarise(result: RunResult) -> dict[str, Any]:
    """Fleet totals, potential saving and regret share, overall and by solar / no solar."""

    def totals(daily: pd.DataFrame) -> dict[str, float]:
        sums = {k: float(daily[k].sum()) for k in BILLS}
        potential = sums["bill_no_battery_gbp"] - sums["bill_hindsight_gbp"]
        return sums | {
            "potential_saving_gbp": potential,
            "regret_share_of_potential": sums["regret_gbp"] / potential if potential else 0.0,
            "homes": int(daily["home_id"].nunique()),
        }

    daily = result.daily.merge(result.fleet[["home_id", "solar_kwp"]], on="home_id")
    return {
        "home_days": len(daily),
        "days": int(daily["date"].nunique()),
        "runtime_s": result.runtime_s,
        "fleet": totals(daily),
        "with_solar": totals(daily[daily["solar_kwp"] > 0])
        if (daily["solar_kwp"] > 0).any()
        else None,
        "without_solar": totals(daily[daily["solar_kwp"] == 0])
        if (daily["solar_kwp"] == 0).any()
        else None,
    }


def format_summary(summary: dict[str, Any], config: SimConfig) -> str:
    """Human-readable summary for the terminal."""
    lines = [
        f"{config.sim_start_date} to {config.sim_end_date} | policy {config.execution_policy} | "
        f"forecast window {config.forecast_window_weeks}w | seed {config.fleet_seed}",
        f"{summary['home_days']} home-days ({summary['fleet']['homes']} homes x "
        f"{summary['days']} days) in {summary['runtime_s']:.1f}s",
        "",
        f"{'':16}{'homes':>6}{'no battery':>12}{'plan':>10}{'hindsight':>11}"
        f"{'saving':>10}{'regret':>9}{'regret %':>10}",
    ]
    for label in ["fleet", "with_solar", "without_solar"]:
        t = summary[label]
        if t is None:
            continue
        lines.append(
            f"{label.replace('_', ' '):16}{t['homes']:>6}{t['bill_no_battery_gbp']:>12.2f}"
            f"{t['bill_plan_gbp']:>10.2f}{t['bill_hindsight_gbp']:>11.2f}{t['saving_gbp']:>10.2f}"
            f"{t['regret_gbp']:>9.2f}{t['regret_share_of_potential']:>10.1%}"
        )
    lines.append("")
    lines.append(
        "GBP, energy only (no standing charge). regret % = regret / (no battery - hindsight)."
    )
    return "\n".join(lines)


def run_id(config: SimConfig, now: datetime) -> str:
    """Folder name: timestamp plus the main run parameters."""
    return (
        f"{now:%Y%m%d-%H%M%S}_{config.execution_policy}_h{config.fleet_homes}"
        f"_s{config.fleet_seed}_w{config.forecast_window_weeks}"
    )


def write_outputs(
    result: RunResult, summary: dict[str, Any], config: SimConfig, run_dir: Path
) -> None:
    """Parquet tables plus config and summary JSON."""
    run_dir.mkdir(parents=True, exist_ok=False)
    result.fleet.to_parquet(run_dir / "fleet.parquet", index=False)
    result.daily.to_parquet(run_dir / "daily.parquet", index=False)
    result.slots.rename_axis("start_utc").reset_index().to_parquet(
        run_dir / "slots.parquet", index=False
    )
    (run_dir / "config.json").write_text(json.dumps(asdict(config), indent=2, default=str))
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str))


def parse_args(argv: Sequence[str] | None, base: SimConfig) -> SimConfig:
    """CLI arguments applied on top of `base` (defaults come from config)."""
    parser = argparse.ArgumentParser(description="Run the battery fleet simulation.")
    parser.add_argument("--start", type=date.fromisoformat, default=base.sim_start_date)
    parser.add_argument("--end", type=date.fromisoformat, default=base.sim_end_date)
    parser.add_argument("--homes", type=int, default=base.fleet_homes)
    parser.add_argument("--seed", type=int, default=base.fleet_seed)
    parser.add_argument("--policy", default=base.execution_policy)
    parser.add_argument("--window", type=int, default=base.forecast_window_weeks)
    args = parser.parse_args(argv)
    if args.end < args.start:
        parser.error("--end must not be before --start")
    return replace(
        base,
        sim_start_date=args.start,
        sim_end_date=args.end,
        fleet_homes=args.homes,
        fleet_seed=args.seed,
        execution_policy=args.policy,
        forecast_window_weeks=args.window,
    )


def main(
    argv: Sequence[str] | None = None,
    base_config: SimConfig | None = None,
    get_json: GetJson | None = None,
    consumption: ConsumptionData | None = None,
) -> Path:
    """Run from the command line; returns the output folder. Tests inject data sources."""
    config = parse_args(argv, base_config or SimConfig())
    inputs = load_inputs(config, get_json or make_http_get_json(config), consumption)
    fleet = generate_fleet(inputs.consumption.households, config)
    result = run_simulation(inputs, fleet, config)
    summary = summarise(result)
    run_dir = config.outputs_dir / run_id(config, datetime.now())
    write_outputs(result, summary, config, run_dir)
    print(format_summary(summary, config))
    print(f"\nResults in {run_dir}/")
    return run_dir


if __name__ == "__main__":
    main()
