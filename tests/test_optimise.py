"""Optimiser sanity checks (docs/engine.md section 7)."""

from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest
from conftest import FakeOctopus

from engine.battery import Battery
from engine.config import SimConfig
from engine.data.octopus import get_prices
from engine.optimise import Plan, optimise

CONFIG = SimConfig()
BATTERY = Battery(capacity_kwh=10.0, power_kw=5.0)
SOC_MIN = BATTERY.soc_min_kwh(CONFIG)
MAX_FLOW = BATTERY.max_energy_per_slot_kwh(CONFIG)  # 2.5 kWh per half-hour
MAX_EXPORT = CONFIG.export_limit_kw * 0.5
EPS = 1e-6


def run(imp, exp, load, solar, soc_start=5.0, soc_end_min=None, config=CONFIG) -> Plan:
    soc_end_min = soc_start if soc_end_min is None else soc_end_min
    return optimise(imp, exp, load, solar, BATTERY, soc_start, soc_end_min, config)


def no_battery_bill_gbp(imp, exp, load, solar) -> float:
    net = np.asarray(load) - np.asarray(solar)
    grid_in = np.clip(net, 0, None)
    grid_out = np.clip(-net, 0, MAX_EXPORT)
    return float((grid_in * imp - grid_out * exp).sum()) / 100


def random_case(seed: int, n: int = 48):
    rng = np.random.default_rng(seed)
    imp = rng.uniform(-5, 45, n)
    exp = np.clip(imp * 0.5 + rng.normal(0, 2, n), 0, None)
    load = rng.uniform(0.05, 2.0, n)
    solar = np.clip(np.sin(np.linspace(0, np.pi, n)) * rng.uniform(0, 3), 0, None)
    return imp, exp, load, solar


def check_physics(plan: Plan, load, solar, soc_start: float) -> None:
    s = plan.slots
    eta = np.sqrt(CONFIG.round_trip_efficiency)
    assert (s["soc_kwh"] >= SOC_MIN - EPS).all() and (s["soc_kwh"] <= 10.0 + EPS).all()
    assert (s["charge_kwh"] <= MAX_FLOW + EPS).all() and (
        s["discharge_kwh"] <= MAX_FLOW + EPS
    ).all()
    assert (s["export_kwh"] <= MAX_EXPORT + EPS).all()
    balance = (
        np.asarray(solar)
        - s["curtailed_kwh"]
        + s["import_kwh"]
        + s["discharge_kwh"]
        - np.asarray(load)
        - s["charge_kwh"]
        - s["export_kwh"]
    )
    assert np.abs(balance).max() < 1e-5
    soc_prev = np.concatenate([[soc_start], s["soc_kwh"].to_numpy()[:-1]])
    expected = soc_prev + s["charge_kwh"] * eta - s["discharge_kwh"] / eta
    assert np.abs(expected - s["soc_kwh"]).max() < 1e-5
    assert ((s["import_kwh"] > EPS) & (s["export_kwh"] > EPS)).sum() == 0
    assert ((s["charge_kwh"] > EPS) & (s["discharge_kwh"] > EPS)).sum() == 0


@pytest.mark.parametrize("seed", range(10))
def test_random_cases_respect_physics_and_beat_no_battery(seed: int) -> None:
    imp, exp, load, solar = random_case(seed)
    plan = run(imp, exp, load, solar)
    check_physics(plan, load, solar, 5.0)
    assert plan.slots["soc_kwh"].iloc[-1] >= 5.0 - EPS
    assert plan.bill_gbp <= no_battery_bill_gbp(imp, exp, load, solar) + EPS


def test_flat_price_no_solar_does_nothing() -> None:
    n = 48
    plan = run([20.0] * n, [10.0] * n, [0.5] * n, [0.0] * n)
    assert plan.slots["charge_kwh"].sum() < 1e-4
    assert plan.slots["discharge_kwh"].sum() < 1e-4


def test_cheap_night_expensive_evening() -> None:
    imp = np.full(48, 20.0)
    imp[2:10] = 5.0  # 01:00-05:00
    imp[34:40] = 40.0  # 17:00-20:00
    load = np.full(48, 0.5)
    plan = run(imp, np.zeros(48), load, np.zeros(48), soc_start=SOC_MIN, soc_end_min=SOC_MIN)
    s = plan.slots
    assert s["charge_kwh"].iloc[2:10].sum() > 5.0
    assert s["discharge_kwh"].iloc[34:40].sum() > 2.5
    assert s["charge_kwh"].iloc[34:40].sum() < EPS
    assert s["discharge_kwh"].iloc[2:10].sum() < EPS


def test_negative_prices_no_simultaneous_flows() -> None:
    # Paid to import, nothing for export: without binaries the LP would import and export at once,
    # and charge and discharge at once, to consume as much paid energy as possible.
    n = 8
    imp, exp = np.full(n, -5.0), np.zeros(n)
    load, solar = np.full(n, 0.3), np.full(n, 1.0)
    plan = run(imp, exp, load, solar)
    check_physics(plan, load, solar, 5.0)
    assert plan.slots["curtailed_kwh"].sum() > 0  # solar switched off: importing pays more


def test_arbitrage_export_from_grid_energy_is_allowed() -> None:
    imp = np.array([5.0] * 4 + [50.0] * 4)
    exp = np.array([0.0] * 4 + [30.0] * 4)
    plan = run(imp, exp, np.zeros(8), np.zeros(8), soc_start=SOC_MIN, soc_end_min=SOC_MIN)
    assert plan.slots["export_kwh"].iloc[4:].sum() > 1.0


@pytest.mark.parametrize("n", [1, 2, 24, 46, 48, 50])
def test_any_horizon(n: int) -> None:
    imp, exp, load, solar = random_case(n, n)
    plan = run(imp, exp, load, solar)
    assert len(plan.slots) == n
    check_physics(plan, load, solar, 5.0)


def test_end_rule_holds_when_discharging_pays() -> None:
    imp = np.array([10.0] * 46 + [100.0] * 2)  # tempting to empty the battery at the end
    plan = run(imp, np.full(48, 1.0), np.full(48, 1.0), np.zeros(48), soc_start=8.0)
    assert plan.slots["soc_kwh"].iloc[-1] >= 8.0 - EPS


def test_wear_cost_reduces_cycling() -> None:
    imp, exp, load, solar = random_case(3)
    free = run(imp, exp, load, solar)
    costly = run(imp, exp, load, solar, config=replace(CONFIG, wear_cost_p_per_kwh=1000.0))
    assert costly.slots["discharge_kwh"].sum() < free.slots["discharge_kwh"].sum()
    assert costly.slots["discharge_kwh"].sum() < EPS


def test_series_index_is_kept() -> None:
    index = pd.date_range("2025-04-01", periods=4, freq="30min", tz="UTC")
    load = pd.Series([0.5] * 4, index=index)
    plan = run([10.0] * 4, [5.0] * 4, load, [0.0] * 4)
    assert plan.slots.index.equals(index)


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="same length"):
        run([1.0], [1.0, 2.0], [1.0], [0.0])
    with pytest.raises(ValueError, match="Starting SoC"):
        run([1.0], [1.0], [1.0], [0.0], soc_start=0.5)
    with pytest.raises(ValueError, match="status"):  # load above the import limit
        run([1.0], [1.0], [50.0], [0.0])


def test_real_agile_day(fake_octopus: FakeOctopus, tmp_path) -> None:
    config = replace(CONFIG, cache_dir=tmp_path)
    day = date(2025, 4, 1)
    prices = get_prices(day, day, config, fake_octopus)
    load = pd.Series(0.4, index=prices.index)
    load.iloc[34:42] = 1.2  # evening peak
    solar = pd.Series(0.0, index=prices.index)
    imp, exp = prices["import_price_p_per_kwh"], prices["export_price_p_per_kwh"]
    plan = optimise(imp, exp, load, solar, BATTERY, 5.0, 5.0, config)
    check_physics(plan, load, solar, 5.0)
    assert plan.bill_gbp < no_battery_bill_gbp(imp, exp, load, solar)
    assert plan.solve_time_s < 5.0
