"""Build API responses from saved runs, using the analysis in `engine.results`."""

import math
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from api.models import (
    DayTotals,
    FleetComparison,
    FleetResult,
    GroupTotals,
    Headline,
    Home,
    HomeDay,
    HomeDayRef,
    HomeDayTotals,
    Homes,
    MonthTotals,
    RunInfo,
    RunSummary,
    SandboxLimits,
    SetupDifference,
    Slot,
)
from api.sandbox import Limits, SandboxRequest
from api.store import RunStore
from engine.results import (
    GROUPS,
    Run,
    daily_table,
    home_day_slots,
    monthly_table,
    run_label,
    seed_differences,
    seed_table,
    worst_home_day,
)
from engine.score import period_totals

DAY_COLUMNS = ["bill_no_battery_gbp", "bill_plan_gbp", "bill_hindsight_gbp", "saving_gbp"]
DAY_COLUMNS += ["regret_gbp"]


def _share(value: Any) -> float | None:
    """Regret share as a float, or None when undefined (no potential saving)."""
    value = float(value)
    return None if math.isnan(value) else value


def run_info(run_id: str, config: dict[str, Any], summary: dict[str, Any]) -> RunInfo:
    """Main settings of a run, from its config and summary JSON."""
    replan = config["execution_policy"] == "replan"
    return RunInfo(
        id=run_id,
        label=run_label(config),
        policy=config["execution_policy"],
        window_weeks=config["forecast_window_weeks"],
        replan_every_slots=config["replan_every_slots"] if replan else None,
        intraday_correction=config.get("intraday_correction", True) if replan else None,
        seed=config["fleet_seed"],
        homes=config["fleet_homes"],
        start_date=config["sim_start_date"],
        end_date=config["sim_end_date"],
        days=summary["days"],
        runtime_s=summary["runtime_s"],
    )


def run_summary(info: RunInfo, summary: dict[str, Any]) -> RunSummary:
    """Period totals for the fleet and for homes with / without solar."""
    groups = []
    for key, label in GROUPS.items():
        t = summary.get(key)
        if t:
            groups.append(
                GroupTotals(
                    group=key,
                    label=label,
                    homes=t["homes"],
                    regret_share=_share(t["regret_share_of_potential"]),
                    **{k: t[k] for k in TOTAL_KEYS},
                )
            )
    return RunSummary(run=info, groups=groups)


TOTAL_KEYS = ["bill_no_battery_gbp", "bill_plan_gbp", "bill_hindsight_gbp", "saving_gbp"]
TOTAL_KEYS += ["regret_gbp", "potential_saving_gbp"]


def months(run: Run, solar: bool | None) -> list[MonthTotals]:
    """Period totals per month (`solar`: None = all homes, True / False = with / without)."""
    table = monthly_table(run, solar)
    return [
        MonthTotals(
            month=int(month),
            regret_share=_share(row["regret_share"]),
            saving_per_home_gbp=row["saving_per_home_gbp"],
            **{k: row[k] for k in TOTAL_KEYS},
        )
        for month, row in table.iterrows()
    ]


def days(run: Run) -> list[DayTotals]:
    """Fleet totals per day, with the day's average import price."""
    return [
        DayTotals(
            date=day,
            avg_import_price_p_per_kwh=row["avg_import_p_per_kwh"],
            **{k: row[k] for k in DAY_COLUMNS},
        )
        for day, row in daily_table(run).iterrows()
    ]


def homes(run: Run) -> Homes:
    """The fleet with each home's period totals, and the home-day with the highest regret."""
    rows = []
    for home in run.fleet.itertuples(index=False):
        t = period_totals(run.daily[run.daily["home_id"] == home.home_id])
        rows.append(
            Home(
                home_id=home.home_id,
                battery_capacity_kwh=home.battery_capacity_kwh,
                battery_power_kw=home.battery_power_kw,
                solar_kwp=home.solar_kwp,
                saving_gbp=t["saving_gbp"],
                regret_gbp=t["regret_gbp"],
                regret_share=_share(t["regret_share_of_potential"]),
            )
        )
    home_id, day = worst_home_day(run)
    return Homes(homes=rows, highest_regret_day=_home_day_ref(run, home_id, day))


def day_homes(run: Run, day: date) -> list[HomeDayTotals] | None:
    """Every home's bills on one day, in fleet order. None if the day is not in the run."""
    d = run.daily
    rows = d[pd.to_datetime(d["date"]).dt.date == day]
    if rows.empty:
        return None
    table = run.fleet.merge(rows, on="home_id")
    fields = list(HomeDayTotals.model_fields)
    return [HomeDayTotals(**{f: r[f] for f in fields}) for r in table.to_dict("records")]


def _daily_row(run: Run, home_id: str, day: date) -> pd.Series | None:
    d = run.daily
    rows = d[(d["home_id"] == home_id) & (pd.to_datetime(d["date"]).dt.date == day)]
    return None if rows.empty else rows.iloc[0]


def _home_day_ref(run: Run, home_id: str, day: date) -> HomeDayRef:
    row = _daily_row(run, home_id, day)
    return HomeDayRef(home_id=home_id, date=day, regret_gbp=row["regret_gbp"])


def home_day(run: Run, home_id: str, day: date, timezone: str) -> HomeDay | None:
    """One home's day: its bills and the half-hourly detail in local time. None if absent."""
    row = _daily_row(run, home_id, day)
    if row is None:
        return None
    slots = home_day_slots(run, home_id, day, timezone)
    fields = [f for f in Slot.model_fields if f != "start_local"]
    return HomeDay(
        home_id=home_id,
        date=day,
        soc_start_kwh=row["soc_start_kwh"],
        soc_end_kwh=row["soc_end_kwh"],
        slots=[
            Slot(start_local=t.to_pydatetime(), **{f: s[f] for f in fields})
            for t, s in slots.iterrows()
        ],
        **{k: row[k] for k in DAY_COLUMNS},
    )


def headline(
    store: RunStore, setup: str, baseline: str, seed: int, **settings: Any
) -> Headline | None:
    """Latest run of `setup` on fleet `seed` with the comparison settings (start, end, homes),
    and the latest `baseline` run on the same fleet. None if `setup` was never run so."""

    def latest(label: str) -> RunInfo | None:
        found = None
        for run_id in store.ids():  # folder names start with the time, so the latest is last
            info = run_info(run_id, *store.meta(run_id))
            wanted = {"start_date": settings["start"], "end_date": settings["end"]}
            if (
                info.label == label
                and info.seed == seed
                and info.homes == settings["homes"]
                and all(str(getattr(info, k)) == str(v) for k, v in wanted.items())
            ):
                found = info
        return found

    run = latest(setup)
    return None if run is None else Headline(run=run, baseline=latest(baseline))


def fleet_comparison(results_dir: Path, baseline: str, **settings: Any) -> FleetComparison | None:
    """Every setup run on all the fleets (seeds) the baseline ran on, with paired differences.

    Setups missing any of those fleets are left out, so each difference compares like with like.
    None if the baseline was never run with these settings.
    """
    table = seed_table(results_dir, **settings)
    if table.empty or baseline not in set(table["setup"]):
        return None
    wide = table.pivot(index="seed", columns="setup", values="regret_share")
    complete = wide.index[wide[baseline].notna()]
    setups = [c for c in wide.columns if wide.loc[complete, c].notna().all()]
    table = table[table["seed"].isin(complete) & table["setup"].isin(setups)]
    regret = seed_differences(table, baseline, "regret_share")
    saving = seed_differences(table, baseline, "saving_gbp")
    differences = [
        SetupDifference(
            setup=setup,
            regret_share_mean=r["mean"],
            regret_share_min=r["min"],
            regret_share_max=r["max"],
            saving_mean_gbp=saving.loc[setup, "mean"],
            saving_min_gbp=saving.loc[setup, "min"],
            saving_max_gbp=saving.loc[setup, "max"],
            fleets=int(r["fleets"]),
            fleets_lower_regret=int(r["fleets_lower"]),
        )
        for setup, r in regret.iterrows()
    ]
    return FleetComparison(
        baseline=baseline,
        seeds=sorted(int(s) for s in complete),
        results=[FleetResult(**r) for r in table.sort_values(["setup", "seed"]).to_dict("records")],
        differences=differences,
    )


def sandbox_limits(limits: Limits, defaults: SandboxRequest) -> SandboxLimits:
    """The sandbox limits as the form needs them."""
    return SandboxLimits(
        first_date=limits.first_date,
        last_date=limits.last_date,
        max_days=limits.max_days,
        max_homes_follow_plan=limits.homes_for("follow_plan"),
        max_homes_replan=limits.homes_for("replan"),
        windows_weeks=list(limits.windows_weeks),
        battery_capacity_kwh_min=limits.battery_capacity_kwh[0],
        battery_capacity_kwh_max=limits.battery_capacity_kwh[1],
        battery_power_kw_min=limits.battery_power_kw[0],
        battery_power_kw_max=limits.battery_power_kw[1],
        replan_every_slots=limits.replan_every_slots,
        defaults=defaults.model_dump(mode="json"),
    )
