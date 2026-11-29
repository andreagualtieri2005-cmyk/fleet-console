"""follow_plan execution: the grid absorbs forecast errors; limits always hold."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from engine.battery import Battery
from engine.config import SimConfig
from engine.execute import execute, follow_plan
from engine.inputs import DayInputs
from engine.optimise import PLAN_COLUMNS, Plan, optimise

CONFIG = SimConfig()
BATTERY = Battery(capacity_kwh=10.0, power_kw=5.0)
MAX_EXPORT = CONFIG.export_limit_kw * 0.5
EPS = 1e-6
ETA = np.sqrt(CONFIG.round_trip_efficiency)


def day(load, solar, imp=None, exp=None, load_fc=None, solar_fc=None) -> DayInputs:
    """Day inputs from arrays; prices and forecasts default to zeros / the actuals."""
    n = len(load)
    index = pd.RangeIndex(n)

    def s(values, default) -> pd.Series:
        return pd.Series(np.asarray(default if values is None else values, float), index=index)

    return DayInputs(
        s(imp, np.zeros(n)), s(exp, np.zeros(n)), s(load_fc, load), s(load, load),
        s(solar_fc, solar), s(solar, solar),
    )  # fmt: skip


def manual_plan(charge: list[float], discharge: list[float]) -> Plan:
    n = len(charge)
    slots = pd.DataFrame(0.0, index=pd.RangeIndex(n), columns=PLAN_COLUMNS)
    slots["charge_kwh"], slots["discharge_kwh"] = charge, discharge
    return Plan(slots, 0.0, 0.0)


def check_physics(executed: pd.DataFrame, load, solar, soc_start: float) -> None:
    s = executed
    balance = (
        np.asarray(solar)
        - s["curtailed_kwh"]
        + s["import_kwh"]
        + s["discharge_kwh"]
        - np.asarray(load)
        - s["charge_kwh"]
        - s["export_kwh"]
    )
    assert np.abs(balance).max() < 1e-9
    assert (s["export_kwh"] <= MAX_EXPORT + EPS).all()
    assert (s["soc_kwh"] >= BATTERY.soc_min_kwh(CONFIG) - EPS).all()
    assert (s["soc_kwh"] <= BATTERY.capacity_kwh + EPS).all()
    assert ((s["import_kwh"] > EPS) & (s["export_kwh"] > EPS)).sum() == 0
    soc_prev = np.concatenate([[soc_start], s["soc_kwh"].to_numpy()[:-1]])
    expected = soc_prev + s["charge_kwh"] * ETA - s["discharge_kwh"] / ETA
    assert np.abs(expected - s["soc_kwh"]).max() < 1e-9


def random_day(seed: int, n: int = 48):
    rng = np.random.default_rng(seed)
    imp = rng.uniform(-5, 45, n)
    exp = np.clip(imp * 0.5, 0, None)
    load_fc = rng.uniform(0.1, 1.5, n)
    solar_fc = np.clip(np.sin(np.linspace(0, np.pi, n)) * 2.0, 0, None)
    load = np.clip(load_fc + rng.normal(0, 0.4, n), 0, None)
    solar = np.clip(solar_fc * rng.uniform(0.3, 1.6, n), 0, None)
    return imp, exp, load_fc, solar_fc, load, solar


def test_perfect_forecast_executes_exactly_the_plan() -> None:
    imp, exp, load_fc, solar_fc, _, _ = random_day(1)
    plan = optimise(imp, exp, load_fc, solar_fc, BATTERY, 5.0, 5.0, CONFIG)
    executed = follow_plan(plan, day(load_fc, solar_fc), BATTERY, 5.0, CONFIG)
    for column in ["charge_kwh", "discharge_kwh", "soc_kwh", "import_kwh", "export_kwh"]:
        np.testing.assert_allclose(executed[column], plan.slots[column], atol=1e-6)


@pytest.mark.parametrize("seed", range(10))
def test_forecast_errors_are_absorbed_by_the_grid(seed: int) -> None:
    imp, exp, load_fc, solar_fc, load, solar = random_day(seed)
    plan = optimise(imp, exp, load_fc, solar_fc, BATTERY, 5.0, 5.0, CONFIG)
    executed = follow_plan(plan, day(load, solar), BATTERY, 5.0, CONFIG)
    check_physics(executed, load, solar, 5.0)


def test_extra_load_is_imported_and_extra_solar_exported() -> None:
    plan = manual_plan([0.0, 0.0], [0.0, 0.0])
    executed = follow_plan(plan, day([1.0, 0.0], [0.0, 0.7]), BATTERY, 5.0, CONFIG)
    assert executed["import_kwh"].tolist() == [1.0, 0.0]
    assert executed["export_kwh"].tolist() == [0.0, 0.7]


def test_export_limit_reduces_discharge_before_curtailing_solar() -> None:
    # Planned 2.0 kWh discharge, actual solar 1.5 and no load: surplus 3.5 > limit 1.84.
    plan = manual_plan([0.0], [2.0])
    executed = follow_plan(plan, day([0.0], [1.5]), BATTERY, 5.0, CONFIG)
    row = executed.iloc[0]
    assert row["export_kwh"] == pytest.approx(MAX_EXPORT)
    assert row["discharge_kwh"] == pytest.approx(MAX_EXPORT - 1.5)  # 0.34 kWh
    assert row["curtailed_kwh"] == 0.0
    # Solar alone above the limit: discharge goes to zero, then solar is curtailed.
    executed = follow_plan(plan, day([0.0], [2.5]), BATTERY, 5.0, CONFIG)
    row = executed.iloc[0]
    assert row["discharge_kwh"] == 0.0
    assert row["curtailed_kwh"] == pytest.approx(2.5 - MAX_EXPORT)
    check_physics(executed, [0.0], [2.5], 5.0)


def test_planned_curtailment_is_followed_and_capped_at_actual_solar() -> None:
    # Negative import price: the plan switches panels off to import (and be paid) more.
    imp, exp = [-4.0, -4.0], [0.0, 0.0]
    plan = optimise(imp, exp, [0.3, 0.3], [1.0, 1.0], BATTERY, 5.0, 5.0, CONFIG)
    assert plan.slots["curtailed_kwh"].tolist() == pytest.approx([1.0, 1.0])
    executed = follow_plan(plan, day([0.3, 0.3], [1.0, 0.4]), BATTERY, 5.0, CONFIG)
    assert executed["curtailed_kwh"].tolist() == pytest.approx([1.0, 0.4])
    check_physics(executed, [0.3, 0.3], [1.0, 0.4], 5.0)


def test_soc_limits_clip_the_plan() -> None:
    # A plan that would overfill the battery (e.g. made from a wrong starting SoC).
    plan = manual_plan([2.5] * 5, [0.0] * 5)
    executed = follow_plan(plan, day([0.0] * 5, [0.0] * 5), BATTERY, 8.0, CONFIG)
    assert executed["soc_kwh"].iloc[-1] == pytest.approx(10.0)
    check_physics(executed, [0.0] * 5, [0.0] * 5, 8.0)


def test_load_above_import_limit_raises() -> None:
    with pytest.raises(ValueError, match="import limit"):
        follow_plan(manual_plan([0.0], [0.0]), day([50.0], [0.0]), BATTERY, 5.0, CONFIG)


def test_policy_is_selected_from_config() -> None:
    plan = manual_plan([1.0], [0.0])
    a = execute(plan, day([0.5], [0.0]), BATTERY, 5.0, CONFIG)
    b = follow_plan(plan, day([0.5], [0.0]), BATTERY, 5.0, CONFIG)
    pd.testing.assert_frame_equal(a, b)
    with pytest.raises(KeyError):
        execute(plan, day([0.5], [0.0]), BATTERY, 5.0, replace(CONFIG, execution_policy="nope"))
