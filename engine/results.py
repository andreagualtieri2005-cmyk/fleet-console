"""Read run folders from `outputs/` and build the tables behind the results notebook."""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

BILLS = ["bill_no_battery_gbp", "bill_plan_gbp", "bill_hindsight_gbp"]
GROUPS = {"fleet": "Fleet", "with_solar": "With solar", "without_solar": "Without solar"}


@dataclass(frozen=True)
class Run:
    """One run folder, loaded."""

    run_dir: Path
    config: dict[str, Any]
    summary: dict[str, Any]
    fleet: pd.DataFrame
    daily: pd.DataFrame
    slots: pd.DataFrame


def load_run(run_dir: Path) -> Run:
    """Load every file written by `engine.run`."""
    return Run(
        run_dir=run_dir,
        config=json.loads((run_dir / "config.json").read_text()),
        summary=json.loads((run_dir / "summary.json").read_text()),
        fleet=pd.read_parquet(run_dir / "fleet.parquet"),
        daily=pd.read_parquet(run_dir / "daily.parquet"),
        slots=pd.read_parquet(run_dir / "slots.parquet"),
    )


def list_runs(outputs_dir: Path) -> pd.DataFrame:
    """One row per run folder with its main settings, newest last."""
    rows = []
    for config_path in sorted(outputs_dir.glob("*/config.json")):
        c = json.loads(config_path.read_text())
        rows.append(
            {
                "run_dir": config_path.parent,
                "policy": c["execution_policy"],
                "homes": c["fleet_homes"],
                "seed": c["fleet_seed"],
                "window": c["forecast_window_weeks"],
                "replan_every": c.get("replan_every_slots", 1),
                "correction": c.get("intraday_correction", True),
                "start": c["sim_start_date"],
                "end": c["sim_end_date"],
            }
        )
    columns = ["run_dir", "policy", "homes", "seed", "window", "replan_every", "correction"]
    columns += ["start", "end"]
    return pd.DataFrame(rows, columns=columns)


def latest_run(outputs_dir: Path, **settings: Any) -> Path | None:
    """Newest run whose settings match, e.g. `latest_run(out, window=4, homes=20)`."""
    runs = list_runs(outputs_dir)
    for key, value in settings.items():
        runs = runs[runs[key] == value]
    return None if runs.empty else Path(runs["run_dir"].iloc[-1])


def period_table(run: Run) -> pd.DataFrame:
    """Three bills, saving, regret and regret share for the fleet and by solar / no solar."""
    rows = []
    for key, label in GROUPS.items():
        t = run.summary.get(key)
        if t:
            rows.append(
                {
                    "group": label,
                    "homes": t["homes"],
                    "no_battery_gbp": t["bill_no_battery_gbp"],
                    "plan_gbp": t["bill_plan_gbp"],
                    "hindsight_gbp": t["bill_hindsight_gbp"],
                    "saving_gbp": t["saving_gbp"],
                    "regret_gbp": t["regret_gbp"],
                    "regret_share": t["regret_share_of_potential"],
                }
            )
    return pd.DataFrame(rows).set_index("group")


def daily_table(run: Run) -> pd.DataFrame:
    """Fleet totals per day, plus the day's average import price (p/kWh)."""
    totals = run.daily.groupby("date")[BILLS + ["saving_gbp", "regret_gbp"]].sum()
    price = (
        run.slots.groupby("date")["import_price_p_per_kwh"].mean().rename("avg_import_p_per_kwh")
    )
    table = totals.join(price)
    table.index = pd.to_datetime(table.index).date
    table.index.name = "date"
    return table


def worst_home_day(run: Run) -> tuple[str, date]:
    """Home and day with the highest regret: where the forecast cost most."""
    row = run.daily.loc[run.daily["regret_gbp"].idxmax()]
    return str(row["home_id"]), pd.Timestamp(row["date"]).date()


def home_day_slots(run: Run, home_id: str, day: date, timezone: str) -> pd.DataFrame:
    """Half-hourly detail for one home and day, indexed by local time."""
    dates = pd.to_datetime(run.slots["date"]).dt.date
    rows = run.slots[(run.slots["home_id"] == home_id) & (dates == day)].copy()
    if rows.empty:
        raise ValueError(f"No slots for {home_id} on {day}")
    rows.index = pd.DatetimeIndex(rows["start_utc"]).tz_convert(timezone)
    rows.index.name = "local_time"
    return rows


def forecast_accuracy(run: Run) -> dict[str, float]:
    """Load forecast error: half-hour MAE, daily MAE and daily bias per home (kWh)."""
    s = run.slots
    error = s["load_forecast_kwh"] - s["load_actual_kwh"]
    daily_error = error.groupby([s["home_id"], s["date"]]).sum()
    daily_actual = s.groupby(["home_id", "date"])["load_actual_kwh"].sum()
    return {
        "load_mae_halfhour_kwh": float(error.abs().mean()),
        "load_mae_daily_kwh": float(daily_error.abs().mean()),
        "load_bias_daily_kwh": float(daily_error.mean()),
        "load_actual_daily_kwh": float(daily_actual.mean()),
    }


def window_comparison(runs: list[Run]) -> pd.DataFrame:
    """Regret and forecast accuracy side by side, one row per forecast window."""
    rows = []
    for run in runs:
        fleet = run.summary["fleet"]
        rows.append(
            {
                "window_weeks": run.config["forecast_window_weeks"],
                "saving_gbp": fleet["saving_gbp"],
                "regret_gbp": fleet["regret_gbp"],
                "potential_saving_gbp": fleet["potential_saving_gbp"],
                "regret_share": fleet["regret_share_of_potential"],
                **forecast_accuracy(run),
            }
        )
    return pd.DataFrame(rows).set_index("window_weeks").sort_index()


def policy_label(config: dict[str, Any]) -> str:
    """Short name for an execution policy setup, e.g. 'replan every 30 min'."""
    if config["execution_policy"] != "replan":
        return config["execution_policy"]
    minutes = config["replan_every_slots"] * config["slot_minutes"]
    every = f"{minutes} min" if minutes < 60 else f"{minutes // 60} h"
    suffix = "" if config.get("intraday_correction", True) else ", no correction"
    return f"replan every {every}{suffix}"


def policy_comparison(runs: list[Run]) -> pd.DataFrame:
    """Saving, regret and runtime side by side, one row per execution policy setup."""
    rows = []
    for run in runs:
        fleet = run.summary["fleet"]
        solves = run.summary.get("replan_solves", 0)
        solve_s = run.summary.get("replan_solve_s", 0.0)
        rows.append(
            {
                "policy": policy_label(run.config),
                "saving_gbp": fleet["saving_gbp"],
                "regret_gbp": fleet["regret_gbp"],
                "regret_share": fleet["regret_share_of_potential"],
                "runtime_s": run.summary["runtime_s"],
                "solves": solves,
                "ms_per_solve": 1000 * solve_s / solves if solves else float("nan"),
            }
        )
    return pd.DataFrame(rows).set_index("policy")
