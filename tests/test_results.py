"""Results helpers on small synthetic run folders written by the real CLI."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from test_run import Router, synthetic_consumption

from engine.config import SimConfig
from engine.results import (
    daily_table,
    forecast_accuracy,
    home_day_slots,
    latest_run,
    list_runs,
    load_bias_by,
    load_run,
    monthly_table,
    period_table,
    policy_comparison,
    policy_label,
    regret_share_by,
    run_label,
    seed_differences,
    seed_table,
    totals_by,
    window_comparison,
    worst_home_day,
)
from engine.run import main


@pytest.fixture(scope="module")
def outputs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp = tmp_path_factory.mktemp("results")
    base = SimConfig(cache_dir=tmp / "cache", outputs_dir=tmp / "outputs")
    consumption = synthetic_consumption(base)
    for window in [1, 2]:
        main(
            [
                "--start",
                "2025-03-31",
                "--end",
                "2025-04-01",
                "--homes",
                "3",
                "--window",
                str(window),
            ],
            base_config=base,
            get_json=Router(),
            consumption=consumption,
        )
    replan_base = replace(base, intraday_load_error_decay=0.6, intraday_solar_error_decay=0.8)
    main(
        ["--start", "2025-03-31", "--end", "2025-04-01", "--homes", "3", "--policy", "replan",
         "--replan-every", "4"],
        base_config=replan_base, get_json=Router(), consumption=consumption,
    )  # fmt: skip
    return tmp / "outputs"


def test_list_and_find_runs(outputs: Path) -> None:
    runs = list_runs(outputs)
    assert sorted(runs.loc[runs["policy"] == "follow_plan", "window"]) == [1, 2]
    assert (runs["homes"] == 3).all()
    assert latest_run(outputs, window=2) is not None
    assert latest_run(outputs, window=8) is None


def test_period_and_daily_tables_add_up(outputs: Path) -> None:
    run = load_run(latest_run(outputs, window=1))
    period = period_table(run)
    assert period.loc["Fleet", "plan_gbp"] == pytest.approx(run.summary["fleet"]["bill_plan_gbp"])
    daily = daily_table(run)
    assert len(daily) == 2
    assert daily["regret_gbp"].sum() == pytest.approx(period.loc["Fleet", "regret_gbp"])
    assert daily["avg_import_p_per_kwh"].notna().all()


def test_worst_home_day_and_its_slots(outputs: Path) -> None:
    run = load_run(latest_run(outputs, window=1))
    home, day = worst_home_day(run)
    assert run.daily["regret_gbp"].max() == pytest.approx(
        run.daily.loc[
            (run.daily["home_id"] == home) & (pd.to_datetime(run.daily["date"]).dt.date == day),
            "regret_gbp",
        ].iloc[0]
    )
    slots = home_day_slots(run, home, day, "Europe/London")
    assert len(slots) == 48
    assert slots.index[0].hour == 0 and slots.index[0].minute == 0  # local midnight
    with pytest.raises(ValueError):
        home_day_slots(run, "nobody", day, "Europe/London")


def test_forecast_accuracy_and_window_comparison(outputs: Path) -> None:
    runs = [load_run(latest_run(outputs, window=w)) for w in [2, 1]]
    table = window_comparison(runs)
    assert list(table.index) == [1, 2]
    accuracy = forecast_accuracy(runs[1])
    assert accuracy["load_mae_halfhour_kwh"] >= 0
    assert table.loc[1, "load_bias_daily_kwh"] == pytest.approx(accuracy["load_bias_daily_kwh"])
    assert table.loc[1, "regret_share"] == pytest.approx(
        table.loc[1, "regret_gbp"] / table.loc[1, "potential_saving_gbp"]
    )


def test_policy_labels_and_comparison(outputs: Path) -> None:
    follow = load_run(latest_run(outputs, policy="follow_plan", window=1))
    rep = load_run(latest_run(outputs, policy="replan", replan_every=4))
    assert policy_label(follow.config) == "follow_plan"
    assert policy_label(rep.config) == "replan every 2 h"
    assert policy_label(rep.config | {"replan_every_slots": 1, "intraday_correction": False}) == (
        "replan every 30 min, no correction"
    )
    table = policy_comparison([follow, rep])
    assert table.loc["replan every 2 h", "solves"] == 3 * 2 * 12
    assert table.loc["replan every 2 h", "ms_per_solve"] > 0
    assert table.loc["follow_plan", "solves"] == 0


def test_monthly_table_adds_up_and_splits_by_solar(outputs: Path) -> None:
    run = load_run(latest_run(outputs, policy="follow_plan", window=1))
    table = monthly_table(run)
    assert list(table.index) == [3, 4]  # 31 Mar and 1 Apr
    assert table["regret_gbp"].sum() == pytest.approx(run.daily["regret_gbp"].sum())
    # The two months are scored separately: the plan's bills differ from the whole run's only by
    # the value of the charge carried across the month boundary.
    assert table["saving_gbp"].sum() == pytest.approx(run.summary["fleet"]["saving_gbp"], abs=0.5)
    assert set(table.columns) >= {
        "bill_hindsight_gbp",
        "potential_saving_gbp",
        "saving_per_home_gbp",
    }
    assert table["regret_share"].iloc[0] == pytest.approx(
        table["regret_gbp"].iloc[0] / table["potential_saving_gbp"].iloc[0]
    )
    with_solar, without = monthly_table(run, solar=True), monthly_table(run, solar=False)
    total = with_solar["saving_gbp"].add(without["saving_gbp"], fill_value=0)
    pd.testing.assert_series_equal(total, table["saving_gbp"], check_names=False)


def test_regret_and_bias_by_period(outputs: Path) -> None:
    runs = {
        f"{w} wk": load_run(latest_run(outputs, policy="follow_plan", window=w)) for w in [1, 2]
    }
    by_season = regret_share_by(runs, "season")
    assert list(by_season.index) == ["Spring"] and list(by_season.columns) == ["1 wk", "2 wk"]
    by_month = regret_share_by(runs, "month")
    assert list(by_month.index) == [3, 4]
    bias = load_bias_by(runs, "month")
    assert bias.notna().all().all()
    with pytest.raises(ValueError):
        regret_share_by(runs, "week")


def test_seed_table_reads_summaries(outputs: Path) -> None:
    table = seed_table(outputs, homes=3)
    assert set(table["setup"]) == {
        "follow_plan, 1 wk",
        "follow_plan, 2 wk",
        "replan every 2 h, 4 wk",
    }
    assert (table["seed"] == 42).all()
    run = load_run(latest_run(outputs, window=1, policy="follow_plan"))
    row = table.set_index("setup").loc[run_label(run.config)]
    assert row["saving_gbp"] == pytest.approx(run.summary["fleet"]["saving_gbp"])
    days = run.summary["days"]
    assert row["saving_per_home_month_gbp"] == pytest.approx(
        run.summary["fleet"]["saving_gbp"] / 3 / days * 365.25 / 12
    )


def test_seed_differences_are_paired() -> None:
    table = pd.DataFrame(
        {
            "seed": [1, 1, 2, 2, 3, 3],
            "setup": ["base", "new"] * 3,
            "regret_share": [0.20, 0.18, 0.30, 0.31, 0.25, 0.22],
        }
    )
    diff = seed_differences(table, baseline="base").loc["new"]
    assert diff["mean"] == pytest.approx((-0.02 + 0.01 - 0.03) / 3)
    assert diff["min"] == pytest.approx(-0.03)
    assert diff["max"] == pytest.approx(0.01)
    assert (diff["fleets"], diff["fleets_lower"]) == (3, 2)
    with pytest.raises(ValueError):
        seed_differences(table, baseline="missing")


def test_regret_share_is_undefined_without_potential_saving() -> None:
    # saving -0.5 and regret +0.5: no potential saving, so no share (not infinity).
    daily = pd.DataFrame(
        {
            "date": [date(2025, 4, 1)],
            "home_id": ["H1"],
            "bill_no_battery_gbp": [1.0],
            "bill_plan_unadjusted_gbp": [1.5],
            "regret_gbp": [0.5],
            "soc_start_kwh": [5.0],
            "soc_end_kwh": [5.0],
            "soc_value_p_per_kwh": [10.0],
        }
    )
    for by in ["month", "season"]:
        row = totals_by(daily, by).iloc[0]
        assert row["potential_saving_gbp"] == 0.0
        assert np.isnan(row["regret_share"])
