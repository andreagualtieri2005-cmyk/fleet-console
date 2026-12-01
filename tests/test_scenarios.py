"""Scenario grid: ids, configs (same households across scenarios) and the resumable runner."""

from dataclasses import replace
from pathlib import Path

import pandas as pd
from test_run import Router, synthetic_consumption

from engine.config import SimConfig
from engine.fleet import generate_fleet
from engine.run import load_inputs
from engine.scenarios import (
    Scenario,
    is_complete,
    pending,
    run_scenario,
    scenario_config,
    scenarios,
)

HOUSEHOLDS = [f"MAC{i:03d}" for i in range(50)]


def test_grid_is_every_combination_with_unique_ids() -> None:
    config = SimConfig()
    grid = scenarios(config)
    expected = (
        len(config.scenario_batteries)
        * len(config.scenario_solar_shares)
        * len(config.scenario_policies)
    )
    assert len(grid) == expected
    assert len({s.id for s in grid}) == expected
    assert Scenario(None, 0.5, "replan").id == "battery-mixed_solar-50_replan"
    assert Scenario((9.5, 3.6), 1.0, "follow_plan").id == "battery-9.5kwh_solar-100_follow_plan"


def test_scenario_config_sets_only_the_grid_settings() -> None:
    base = SimConfig()
    config = scenario_config(base, Scenario((5.0, 2.5), 1.0, "replan"))
    assert config.battery_capacity_kwh_range == (5.0, 5.0)
    assert config.battery_power_kw_range == (2.5, 2.5)
    assert config.solar_share == 1.0
    assert config.execution_policy == "replan"
    assert config.forecast_window_weeks == base.scenario_window_weeks
    mixed = scenario_config(base, Scenario(None, 0.5, "follow_plan"))
    assert mixed.battery_capacity_kwh_range == base.battery_capacity_kwh_range


def test_scenarios_share_households_and_panel_sizes() -> None:
    """Changing battery or solar share must not change which homes are in the fleet."""
    base = SimConfig()
    fleets = {s: generate_fleet(HOUSEHOLDS, scenario_config(base, s)) for s in scenarios(base)}
    reference = [h.household_id for h in fleets[scenarios(base)[0]]]
    for scenario, fleet in fleets.items():
        assert [h.household_id for h in fleet] == reference
        kwp = [h.solar_kwp for h in fleet]
        if scenario.solar_share == 0.0:
            assert all(k == 0 for k in kwp)
        if scenario.solar_share == 1.0:
            assert all(k > 0 for k in kwp)
        if scenario.battery is not None:
            assert {h.battery.capacity_kwh for h in fleet} == {scenario.battery[0]}
    # the panel a home gets is the same whenever it has one
    full = fleets[Scenario(None, 1.0, "follow_plan")]
    half = fleets[Scenario(None, 0.5, "follow_plan")]
    assert all(h.solar_kwp in (0.0, f.solar_kwp) for h, f in zip(half, full, strict=True))


def test_run_scenario_writes_a_complete_folder_and_pending_skips_it(tmp_path: Path) -> None:
    base = SimConfig(
        cache_dir=tmp_path / "cache",
        scenarios_dir=tmp_path / "scenarios",
        sim_start_date=pd.Timestamp("2025-03-31").date(),
        sim_end_date=pd.Timestamp("2025-04-01").date(),
        fleet_homes=3,
        scenario_batteries=(None, (5.0, 2.5)),
        scenario_solar_shares=(0.0,),
        scenario_policies=("follow_plan",),
        scenario_window_weeks=1,
    )
    inputs = load_inputs(base, Router(), synthetic_consumption(base))
    todo = pending(base)
    assert len(todo) == 2
    config, run_dir = todo[0]
    assert run_scenario(config, run_dir, inputs) == run_dir.name
    assert is_complete(run_dir)
    assert not run_dir.with_name(run_dir.name + ".partial").exists()
    assert [d.name for _, d in pending(base)] == [todo[1][1].name]
    assert pending(replace(base, scenario_batteries=(None,))) == []
