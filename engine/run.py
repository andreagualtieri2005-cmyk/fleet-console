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
from engine.consumption import ConsumptionData, actual_load_kwh, forecast_load_kwh, warmup_start
from engine.data.http import GetJson, make_http_get_json
from engine.data.octopus import get_prices
from engine.data.weather import get_actual_irradiance, get_day_ahead_irradiance
from engine.fleet import Home, fleet_frame, generate_fleet
from engine.inputs import DayInputs
from engine.intraday import estimate_load_decay, estimate_solar_decay
from engine.score import period_totals
from engine.simulate import simulate_day
from engine.solar import solar_kwh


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
    """Prices and weather for the simulation period, plus the processed consumption subset.

    Weather also covers the warm-up days when the solar error decay has to be estimated.
    """
    start, end = config.sim_start_date, config.sim_end_date
    weather_start = warmup_start(config) if _needs_solar_decay(config) else start
    return RunInputs(
        prices=get_prices(start, end, config, get_json),
        irradiance_actual_w_per_m2=get_actual_irradiance(weather_start, end, config, get_json),
        irradiance_forecast_w_per_m2=get_day_ahead_irradiance(weather_start, end, config, get_json),
        consumption=consumption or ConsumptionData.load(config),
    )


def _uses_correction(config: SimConfig) -> bool:
    return config.execution_policy == "replan" and config.intraday_correction


def _needs_solar_decay(config: SimConfig) -> bool:
    return _uses_correction(config) and config.intraday_solar_error_decay is None


def with_error_decays(config: SimConfig, inputs: RunInputs) -> SimConfig:
    """Fill in intraday error decays not set in config, measured on the warm-up days only."""
    if not _uses_correction(config):
        return config
    first = warmup_start(config)
    days = [first + timedelta(days=i) for i in range((config.sim_start_date - first).days)]
    load_decay = config.intraday_load_error_decay
    if load_decay is None:
        load_decay = estimate_load_decay(inputs.consumption, days, config)
    solar_decay = config.intraday_solar_error_decay
    if solar_decay is None:
        solar_decay = estimate_solar_decay(
            inputs.irradiance_actual_w_per_m2, inputs.irradiance_forecast_w_per_m2, days, config
        )
    return replace(
        config, intraday_load_error_decay=load_decay, intraday_solar_error_decay=solar_decay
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
    plan_soc = dict(soc)  # end-of-day SoC as known at the next plan time (16:30)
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
                day, home.home_id, day_inputs, home.battery, soc[home.home_id], config,
                plan_soc_kwh=plan_soc[home.home_id],
            )  # fmt: skip
            soc[home.home_id] = result.soc_end_kwh
            plan_soc[home.home_id] = result.summary["expected_soc_end_kwh"]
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
    """Fleet totals (`period_totals`), potential saving and regret share, overall and by solar."""

    def totals(daily: pd.DataFrame) -> dict[str, float]:
        return period_totals(daily) | {"homes": int(daily["home_id"].nunique())}

    daily = result.daily.merge(result.fleet[["home_id", "solar_kwp"]], on="home_id")
    return {
        "home_days": len(daily),
        "days": int(daily["date"].nunique()),
        "runtime_s": result.runtime_s,
        "replan_solves": int(daily["replan_solves"].sum()),
        "replan_solve_s": float(daily["replan_solve_s"].sum()),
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
    ]
    if config.execution_policy == "replan":
        correction = (
            f"intraday correction on (decay per slot: load {config.intraday_load_error_decay:.2f}, "
            f"solar {config.intraday_solar_error_decay:.2f})"
            if config.intraday_correction
            else "intraday correction off"
        )
        lines.append(
            f"re-plan every {config.replan_every_slots} slot(s), {correction}; "
            f"{summary['replan_solves']} solves, {summary['replan_solve_s']:.1f}s solving"
        )
    lines += [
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
        + (f"_r{config.replan_every_slots}" if config.execution_policy == "replan" else "")
        + ("_nc" if config.execution_policy == "replan" and not config.intraday_correction else "")
    )


RUN_FILES = ["config.json", "summary.json", "fleet.parquet", "daily.parquet", "slots.parquet"]


def is_complete(run_dir: Path) -> bool:
    """True if `run_dir` holds every file `write_outputs` writes."""
    return all((run_dir / f).is_file() for f in RUN_FILES)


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


def simulate_and_write(
    config: SimConfig, inputs: RunInputs, run_dir: Path
) -> tuple[SimConfig, dict[str, Any]]:
    """Fleet, simulation, summary and output folder for one run (shared by the CLI and the API).

    Returns the config as run (error decays filled in) and the summary.
    """
    config = with_error_decays(config, inputs)
    fleet = generate_fleet(inputs.consumption.households, config)
    result = run_simulation(inputs, fleet, config)
    summary = summarise(result)
    write_outputs(result, summary, config, run_dir)
    return config, summary


def parse_args(argv: Sequence[str] | None, base: SimConfig) -> SimConfig:
    """CLI arguments applied on top of `base` (defaults come from config)."""
    parser = argparse.ArgumentParser(description="Run the battery fleet simulation.")
    parser.add_argument("--start", type=date.fromisoformat, default=base.sim_start_date)
    parser.add_argument("--end", type=date.fromisoformat, default=base.sim_end_date)
    parser.add_argument("--homes", type=int, default=base.fleet_homes)
    parser.add_argument("--seed", type=int, default=base.fleet_seed)
    parser.add_argument("--policy", default=base.execution_policy)
    parser.add_argument("--window", type=int, default=base.forecast_window_weeks)
    parser.add_argument("--replan-every", type=int, default=base.replan_every_slots)
    parser.add_argument(
        "--no-correction", action="store_true", help="replan without intraday forecast correction"
    )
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
        replan_every_slots=args.replan_every,
        intraday_correction=base.intraday_correction and not args.no_correction,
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
    run_dir = config.outputs_dir / run_id(config, datetime.now())
    config, summary = simulate_and_write(config, inputs, run_dir)
    print(format_summary(summary, config))
    print(f"\nResults in {run_dir}/")
    return run_dir


if __name__ == "__main__":
    main()
