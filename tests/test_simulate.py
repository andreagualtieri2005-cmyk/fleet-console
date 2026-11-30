"""Daily loop and scoring: three bills, saving, regret, SoC fairness."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from engine.battery import Battery
from engine.config import SimConfig
from engine.score import bill_gbp, no_battery_flows, period_totals, soc_adjustment_gbp
from engine.simulate import DayInputs, simulate_day

CONFIG = SimConfig()
BATTERY = Battery(capacity_kwh=10.0, power_kw=5.0)
DAY = date(2025, 4, 1)
TOL_GBP = 0.01


def inputs(seed: int, noise: bool = True, n: int = 48) -> DayInputs:
    rng = np.random.default_rng(seed)
    index = pd.date_range("2025-03-31 23:00", periods=n, freq="30min", tz="UTC")
    imp = rng.uniform(-5, 45, n)
    load_fc = rng.uniform(0.1, 1.5, n)
    solar_fc = np.clip(np.sin(np.linspace(0, np.pi, n)) * rng.uniform(0, 2.5), 0, None)
    load = np.clip(load_fc + rng.normal(0, 0.4, n), 0, None) if noise else load_fc
    solar = np.clip(solar_fc * rng.uniform(0.3, 1.6, n), 0, None) if noise else solar_fc

    def s(values) -> pd.Series:
        return pd.Series(values, index=index)

    return DayInputs(
        s(imp), s(np.clip(imp * 0.5, 0, None)), s(load_fc), s(load), s(solar_fc), s(solar)
    )


def test_bill_and_no_battery_by_hand() -> None:
    assert bill_gbp([1.0, 2.0], [0.5, 0.0], [10.0, 20.0], [4.0, 4.0]) == pytest.approx(0.48)
    flows = no_battery_flows([1.0, 0.2, 0.0], [0.0, 1.0, 3.0], CONFIG)
    assert flows["import_kwh"].tolist() == [1.0, 0.0, 0.0]
    assert flows["export_kwh"].tolist() == pytest.approx([0.0, 0.8, 1.84])
    assert flows["curtailed_kwh"].tolist() == pytest.approx([0.0, 0.0, 3.0 - 1.84])


def test_soc_adjustment_by_hand() -> None:
    # 1 kWh more left in the battery than hindsight, average import price 20p -> 20p credit.
    assert soc_adjustment_gbp(6.0, 5.0, [10.0, 30.0]) == pytest.approx(0.20)
    assert soc_adjustment_gbp(5.0, 6.0, [10.0, 30.0]) == pytest.approx(-0.20)


def test_perfect_forecast_has_no_regret() -> None:
    result = simulate_day(DAY, "A", inputs(1, noise=False), BATTERY, 5.0, CONFIG)
    assert abs(result.summary["regret_gbp"]) < 1e-4


@pytest.mark.parametrize("seed", range(20))
def test_bill_ordering(seed: int) -> None:
    s = simulate_day(DAY, "A", inputs(seed), BATTERY, 5.0, CONFIG).summary
    assert s["bill_hindsight_gbp"] <= s["bill_no_battery_gbp"] + 1e-6
    assert s["bill_hindsight_gbp"] <= s["bill_plan_gbp"] + TOL_GBP
    assert s["saving_gbp"] == pytest.approx(s["bill_no_battery_gbp"] - s["bill_plan_gbp"])
    assert s["regret_gbp"] == pytest.approx(s["bill_plan_gbp"] - s["bill_hindsight_gbp"])


def test_summary_and_detail_shape() -> None:
    result = simulate_day(DAY, "A", inputs(2), BATTERY, 5.0, CONFIG)
    expected = {
        "date", "home_id", "bill_no_battery_gbp", "bill_plan_gbp", "bill_hindsight_gbp",
        "saving_gbp", "regret_gbp", "kwh_charged", "kwh_discharged", "kwh_exported",
        "kwh_curtailed",
    }  # fmt: skip
    assert expected <= set(result.summary)
    assert len(result.slots) == 48
    assert result.soc_end_kwh == result.summary["soc_end_kwh"]
    assert {"load_forecast_kwh", "load_actual_kwh", "soc_kwh", "import_kwh"} <= set(
        result.slots.columns
    )


def test_misaligned_inputs_raise() -> None:
    good = inputs(3)
    shifted = good.load_actual_kwh.copy()
    shifted.index = shifted.index + pd.Timedelta(minutes=30)
    with pytest.raises(ValueError, match="same slot index"):
        DayInputs(
            good.import_price_p_per_kwh,
            good.export_price_p_per_kwh,
            good.load_forecast_kwh,
            shifted,
            good.solar_forecast_kwh,
            good.solar_actual_kwh,
        )


def test_expected_soc_uses_actual_soc_at_plan_time() -> None:
    from engine.optimise import PLAN_COLUMNS, Plan
    from engine.simulate import expected_soc_at_next_plan

    index = pd.date_range("2025-03-31 23:00", periods=48, freq="30min", tz="UTC")
    planned = pd.DataFrame(0.0, index=index, columns=PLAN_COLUMNS)
    planned.iloc[40:44, planned.columns.get_loc("charge_kwh")] = 1.0  # after 16:30 BST
    eta = np.sqrt(CONFIG.round_trip_efficiency)
    planned["soc_kwh"] = 4.0 + (planned["charge_kwh"] * eta).cumsum()
    plan = Plan(planned, 0.0, 0.0)
    # Execution ran 1 kWh above plan all day (e.g. a clipped discharge in the morning).
    executed = planned.copy()
    executed["soc_kwh"] += 1.0
    expected = expected_soc_at_next_plan(DAY, plan, executed, 4.0, BATTERY, CONFIG)
    assert expected == pytest.approx(planned["soc_kwh"].iloc[-1] + 1.0)
    # A deviation that only happens after 16:30 is not known at plan time.
    late = planned.copy()
    late.loc[late.index >= pd.Timestamp("2025-04-01 15:30", tz="UTC"), "soc_kwh"] += 2.0
    expected = expected_soc_at_next_plan(DAY, plan, late, 4.0, BATTERY, CONFIG)
    assert expected == pytest.approx(planned["soc_kwh"].iloc[-1])


def test_end_floor_is_start_capped_at_reference() -> None:
    reference = CONFIG.soc_start_share * BATTERY.capacity_kwh
    assert BATTERY.end_soc_floor_kwh(3.0, CONFIG) == 3.0
    assert BATTERY.end_soc_floor_kwh(9.0, CONFIG) == reference


def test_surplus_above_reference_can_be_sold() -> None:
    """A day starting above the reference may end at the reference, not its start (no ratchet)."""
    n = 8
    index = pd.date_range("2025-03-31 23:00", periods=n, freq="30min", tz="UTC")
    s = lambda v: pd.Series(np.full(n, v, dtype=float), index=index)  # noqa: E731
    day = DayInputs(s(20.0), s(15.0), s(0.2), s(0.2), s(0.0), s(0.0))
    result = simulate_day(DAY, "H", day, BATTERY, 9.0, CONFIG)
    reference = CONFIG.soc_start_share * BATTERY.capacity_kwh
    assert result.soc_end_kwh == pytest.approx(reference, abs=1e-6)
    assert result.summary["bill_hindsight_gbp"] < 0  # the surplus earned money


def test_period_totals_by_hand() -> None:
    """Energy credited at the end of day 1 and used on day 2 is counted once, not twice."""
    daily = pd.DataFrame(
        {
            "date": [date(2025, 4, 2), date(2025, 4, 1)],  # unsorted on purpose
            "home_id": ["H", "H"],
            "bill_no_battery_gbp": [10.0, 10.0],
            "bill_plan_unadjusted_gbp": [5.0, 6.0],
            "regret_gbp": [0.5, 1.0],
            "soc_start_kwh": [6.0, 5.0],
            "soc_end_kwh": [5.5, 6.0],
            "soc_value_p_per_kwh": [30.0, 20.0],
        }
    )
    t = period_totals(daily)
    stored_gbp = (5.5 - 5.0) * 30.0 / 100  # charge gained over the period, at the last day's price
    assert t["bill_plan_gbp"] == pytest.approx(11.0 - stored_gbp)
    assert t["regret_gbp"] == pytest.approx(1.5)
    assert t["bill_hindsight_gbp"] == pytest.approx(11.0 - stored_gbp - 1.5)
    assert t["saving_gbp"] == pytest.approx(20.0 - t["bill_plan_gbp"])
    assert t["potential_saving_gbp"] == pytest.approx(t["saving_gbp"] + 1.5)
    assert t["regret_share_of_potential"] == pytest.approx(1.5 / t["potential_saving_gbp"])
    with pytest.raises(ValueError, match="soc_value"):
        period_totals(daily.drop(columns="soc_value_p_per_kwh"))
