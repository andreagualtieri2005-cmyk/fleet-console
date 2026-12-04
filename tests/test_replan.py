"""replan (intraday MPC): no look-ahead, consistency with follow_plan, late-day feasibility."""

from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from engine.battery import Battery
from engine.config import SimConfig
from engine.execute import follow_plan, reachable_soc_kwh, replan
from engine.inputs import DayInputs
from engine.optimise import optimise
from engine.score import bill_gbp
from engine.simulate import simulate_day

BATTERY = Battery(capacity_kwh=10.0, power_kw=5.0)
NO_CORRECTION = SimConfig(
    execution_policy="replan", intraday_correction=False, replan_every_slots=1
)
WITH_CORRECTION = SimConfig(
    execution_policy="replan",
    intraday_load_error_decay=0.7,
    intraday_solar_error_decay=0.8,
    replan_every_slots=1,
)


def random_inputs(seed: int, noise: bool = True, n: int = 48) -> DayInputs:
    rng = np.random.default_rng(seed)
    index = pd.date_range("2025-03-31 23:00", periods=n, freq="30min", tz="UTC")
    imp = rng.uniform(-5, 45, n)
    load_fc = rng.uniform(0.1, 1.5, n)
    solar_fc = np.clip(np.sin(np.linspace(0, np.pi, n)) * rng.uniform(0, 2.5), 0, None)
    load = np.clip(load_fc + rng.normal(0, 0.4, n), 0, None) if noise else load_fc
    solar = np.clip(solar_fc * rng.uniform(0.3, 1.6, n), 0, None) if noise else solar_fc

    def s(v) -> pd.Series:
        return pd.Series(v, index=index)

    return DayInputs(
        s(imp), s(np.clip(imp * 0.5, 0, None)), s(load_fc), s(load), s(solar_fc), s(solar)
    )


def day_ahead(inputs: DayInputs, soc: float, config: SimConfig):
    return optimise(
        inputs.import_price_p_per_kwh, inputs.export_price_p_per_kwh, inputs.load_forecast_kwh,
        inputs.solar_forecast_kwh, BATTERY, soc, soc, config,
    )  # fmt: skip


def bill(executed: pd.DataFrame, inputs: DayInputs) -> float:
    return bill_gbp(
        executed["import_kwh"], executed["export_kwh"], inputs.import_price_p_per_kwh,
        inputs.export_price_p_per_kwh,
    )  # fmt: skip


@pytest.mark.parametrize("seed", range(5))
def test_without_new_information_replan_matches_follow_plan(seed: int) -> None:
    # Same forecasts and, as long as execution never clips the plan, SoC exactly as planned:
    # re-optimising the rest of the day gives back the day-ahead plan.
    rng = np.random.default_rng(seed)
    n = 48
    index = pd.date_range("2025-03-31 23:00", periods=n, freq="30min", tz="UTC")
    imp = rng.uniform(5, 45, n)
    load_fc = rng.uniform(0.3, 1.5, n)
    load = load_fc + rng.normal(0, 0.1, n)

    def s(v) -> pd.Series:
        return pd.Series(v, index=index)

    zeros = np.zeros(n)
    inputs = DayInputs(s(imp), s(zeros), s(load_fc), s(load), s(zeros), s(zeros))
    plan = day_ahead(inputs, 5.0, NO_CORRECTION)
    a = follow_plan(plan, inputs, BATTERY, 5.0, NO_CORRECTION)
    np.testing.assert_allclose(a["soc_kwh"], plan.slots["soc_kwh"], atol=1e-6)  # no clipping
    b = replan(plan, inputs, BATTERY, 5.0, NO_CORRECTION)
    assert bill(b, inputs) == pytest.approx(bill(a, inputs), abs=0.005)
    assert b.attrs["solves"] == 48


def test_perfect_forecast_replan_has_no_regret() -> None:
    config = replace(WITH_CORRECTION)
    result = simulate_day(
        date(2025, 4, 1), "A", random_inputs(1, noise=False), BATTERY, 5.0, config
    )
    assert abs(result.summary["regret_gbp"]) < 1e-3


def test_decisions_never_use_future_actuals() -> None:
    inputs = random_inputs(3)
    plan = day_ahead(inputs, 5.0, WITH_CORRECTION)
    base = replan(plan, inputs, BATTERY, 5.0, WITH_CORRECTION)
    k = 20
    load = inputs.load_actual_kwh.copy()
    solar = inputs.solar_actual_kwh.copy()
    load.iloc[k:] += 3.0
    solar.iloc[k:] = 0.0
    changed = replace(inputs, load_actual_kwh=load, solar_actual_kwh=solar)
    other = replan(plan, changed, BATTERY, 5.0, WITH_CORRECTION)
    pd.testing.assert_frame_equal(base.iloc[:k], other.iloc[:k])
    assert not base.iloc[k + 1 :].equals(other.iloc[k + 1 :])


def test_end_rule_relaxes_to_what_is_reachable() -> None:
    # Plan: discharge in the expensive slot 0, refill in slots 1-2 to end back at 9 kWh. Actual:
    # a huge load in slot 1 hits the import limit, blocking the refill; the last re-plan can no
    # longer reach 9 in one slot, so it must aim for what is reachable instead of failing.
    index = pd.date_range("2025-03-31 23:00", periods=3, freq="30min", tz="UTC")

    def s(v) -> pd.Series:
        return pd.Series(np.asarray(v, float), index=index)

    zeros = [0.0, 0.0, 0.0]
    load_fc, load = [2.0, 0.1, 0.1], [2.0, 11.4, 0.1]
    exp = [40.0, 0.0, 0.0]
    inputs = DayInputs(s([50.0, 5.0, 5.0]), s(exp), s(load_fc), s(load), s(zeros), s(zeros))
    config = replace(NO_CORRECTION, soc_start_share=0.9)  # reference 9 kWh: the floor stays at 9
    plan = day_ahead(inputs, 9.0, config)
    assert plan.slots["charge_kwh"].iloc[1] > 0  # refill must start in slot 1
    executed = replan(plan, inputs, BATTERY, 9.0, config)  # must not raise
    soc_before_last = executed["soc_kwh"].iloc[1]
    reachable = reachable_soc_kwh(soc_before_last, 1, BATTERY, config)
    assert reachable < 9.0
    assert executed["soc_kwh"].iloc[-1] == pytest.approx(reachable, abs=1e-3)


def test_replan_every_four_slots() -> None:
    inputs = random_inputs(5)
    config = replace(WITH_CORRECTION, replan_every_slots=4)
    executed = replan(day_ahead(inputs, 5.0, config), inputs, BATTERY, 5.0, config)
    assert executed.attrs["solves"] == 12
    assert len(executed) == 48


def test_correction_helps_when_errors_persist() -> None:
    # Load runs 0.6 kWh above forecast all evening: the corrected re-plan should do better.
    n = 48
    index = pd.date_range("2025-03-31 23:00", periods=n, freq="30min", tz="UTC")
    imp = np.full(n, 15.0)
    imp[34:40] = 45.0  # evening peak
    load_fc = np.full(n, 0.3)
    load = load_fc.copy()
    load[30:44] += 0.6
    s = lambda v: pd.Series(v, index=index)  # noqa: E731
    inputs = DayInputs(s(imp), s(np.zeros(n)), s(load_fc), s(load), s(np.zeros(n)), s(np.zeros(n)))
    plan = day_ahead(inputs, 5.0, NO_CORRECTION)
    plain = replan(plan, inputs, BATTERY, 5.0, NO_CORRECTION)
    corrected = replan(
        plan, inputs, BATTERY, 5.0, replace(WITH_CORRECTION, intraday_load_error_decay=0.95)
    )
    assert bill(corrected, inputs) < bill(plain, inputs) - 0.05


def test_invalid_settings_raise() -> None:
    inputs = random_inputs(6, n=4)
    plan = day_ahead(inputs, 5.0, NO_CORRECTION)
    with pytest.raises(ValueError, match="at least 1"):
        replan(plan, inputs, BATTERY, 5.0, replace(NO_CORRECTION, replan_every_slots=0))
    with pytest.raises(ValueError, match="decays"):
        replan(plan, inputs, BATTERY, 5.0, SimConfig(execution_policy="replan"))


def test_expected_soc_uses_the_latest_replan_by_plan_time() -> None:
    """Tomorrow's plan starts from what the battery will do after 16:30 as last re-planned."""
    from engine.simulate import expected_soc_at_next_plan

    day = date(2025, 4, 1)  # slots start 2025-03-31 23:00 UTC; plan time 15:30 UTC = slot 33
    cut = 33
    rng = np.random.default_rng(3)
    base = random_inputs(11, noise=False)
    load = base.load_actual_kwh.copy()
    load.iloc[:cut] += rng.uniform(0.0, 0.8, cut)  # surprises only before the plan time
    inputs = DayInputs(
        base.import_price_p_per_kwh, base.export_price_p_per_kwh, base.load_forecast_kwh,
        load, base.solar_forecast_kwh, base.solar_actual_kwh,
    )  # fmt: skip
    config = replace(NO_CORRECTION, replan_every_slots=1)
    plan = day_ahead(inputs, 5.0, config)
    executed = replan(plan, inputs, BATTERY, 5.0, config)
    expected = expected_soc_at_next_plan(day, plan, executed, 5.0, BATTERY, config)
    # After the plan time the re-plan made at 16:30 runs exactly, so the projection is exact.
    assert expected == pytest.approx(executed["soc_kwh"].iloc[-1], abs=1e-6)


def test_expected_soc_picks_the_replan_in_force_at_plan_time() -> None:
    from engine.optimise import PLAN_COLUMNS, Plan
    from engine.simulate import expected_soc_at_next_plan

    day = date(2025, 4, 1)
    index = pd.date_range("2025-03-31 23:00", periods=48, freq="30min", tz="UTC")
    flat = pd.DataFrame(0.0, index=index, columns=PLAN_COLUMNS)
    flat["soc_kwh"] = 5.0
    plan = Plan(flat, 0.0, 0.0)  # day-ahead: do nothing
    executed = flat.copy()
    charge_rest = lambda first: np.column_stack([np.full(48 - first, 0.1), np.zeros(48 - first)])  # noqa: E731
    later = np.column_stack([np.zeros(12), np.full(12, 0.2)])  # made at 18:00: after plan time
    executed.attrs["replans"] = ((0, np.zeros((48, 2))), (32, charge_rest(32)), (36, later))
    eta = np.sqrt(SimConfig().round_trip_efficiency)
    expected = expected_soc_at_next_plan(day, plan, executed, 5.0, BATTERY, SimConfig())
    assert expected == pytest.approx(5.0 + 15 * 0.1 * eta)  # slots 33..47 from the 16:00 re-plan
    # follow_plan (no re-plans): the day-ahead plan's intentions, unchanged behaviour.
    executed.attrs = {}
    assert expected_soc_at_next_plan(day, plan, executed, 5.0, BATTERY, SimConfig()) == 5.0
