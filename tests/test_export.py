"""Static export: files hold the same answers as the API (rounded; tables as columns)."""

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_run import Router, synthetic_consumption

from api.export import columns, export, home_day_columns, rounded
from api.main import create_app
from api.models import HomeDay, StaticIndex
from api.settings import Settings
from engine.config import SimConfig
from engine.run import load_inputs, main
from engine.scenarios import pending, run_scenario

START, END = date(2025, 3, 31), date(2025, 4, 1)
DECIMALS = 3


@pytest.fixture(scope="module")
def setup(tmp_path_factory: pytest.TempPathFactory) -> tuple[Settings, SimConfig, Path]:
    tmp = tmp_path_factory.mktemp("export")
    config = SimConfig(
        cache_dir=tmp / "cache",
        outputs_dir=tmp / "outputs",
        processed_dir=tmp / "processed",  # no bundle: the API's sandbox is off
        scenarios_dir=tmp / "outputs" / "scenarios",
        sim_start_date=START,
        sim_end_date=END,
        fleet_homes=3,
        fleet_seed=1,
        scenario_batteries=(None, (5.0, 2.5)),
        scenario_solar_shares=(1.0,),
        scenario_policies=("follow_plan",),
        scenario_window_weeks=1,
        scenario_sample_days=(END,),
        export_decimals=DECIMALS,
    )
    consumption = synthetic_consumption(config)
    for window in (1, 2):
        main(
            ["--start", str(START), "--end", str(END), "--homes", "3", "--seed", "1",
             "--window", str(window)],
            base_config=config, get_json=Router(), consumption=consumption,
        )  # fmt: skip
    inputs = load_inputs(config, Router(), consumption)
    for scenario_config, run_dir in pending(config):
        run_scenario(scenario_config, run_dir, inputs)
    settings = Settings(
        results_dir=config.outputs_dir,
        comparison_start=START,
        comparison_end=END,
        comparison_homes=3,
        comparison_baseline="follow_plan, 1 wk",
        headline_setup="follow_plan, 2 wk",
        headline_seed=1,
    )
    out = tmp / "data"
    export(settings, config, out)
    return settings, config, out


@pytest.fixture(scope="module")
def api(setup) -> TestClient:
    settings, config, _ = setup
    return TestClient(create_app(settings, base_config=config))


def read(path: Path):
    return json.loads(path.read_text())


def test_columns_and_rounding() -> None:
    assert columns([{"a": 1, "b": 2}, {"a": 3, "b": 4}]) == {"a": [1, 3], "b": [2, 4]}
    assert columns([]) == {}
    assert rounded({"x": [1.23456, -0.0001], "y": "s", "z": 2}, 3) == {
        "x": [1.235, 0.0], "y": "s", "z": 2,
    }  # fmt: skip
    assert str(rounded(-0.0001, 3)) == "0.0"
    assert home_day_columns(None) is None


def test_index_lists_headline_baseline_and_scenarios(setup, api: TestClient) -> None:
    _, _, out = setup
    index = StaticIndex.model_validate(read(out / "index.json"))
    headline = api.get("/headline").json()
    assert index.headline.run.id == headline["run"]["id"]
    assert index.full_detail == []  # explorer files are off by default
    assert [s.id for s in index.scenarios] == [
        "battery-mixed_solar-100_follow_plan",
        "battery-5kwh_solar-100_follow_plan",
    ]
    assert index.scenarios[1].battery_capacity_kwh == 5.0
    assert index.scenarios[0].battery_capacity_kwh is None
    assert {r.id for r in index.runs} == {headline["run"]["id"], headline["baseline"]["id"]} | {
        s.id for s in index.scenarios
    }
    assert index.sample_days == [END]
    assert index.comparison is not None
    assert read(out / "index.json")["comparison"] == rounded(
        api.get("/comparisons/fleets").json(), DECIMALS
    )


def test_run_files_match_the_api(setup, api: TestClient) -> None:
    _, _, out = setup
    run_id = read(out / "index.json")["headline"]["run"]["id"]
    folder = out / "runs" / run_id
    for name in ["summary", "months", "days", "homes"]:
        assert read(folder / f"{name}.json") == rounded(
            api.get(f"/runs/{run_id}/{name}").json(), DECIMALS
        )
    assert read(folder / "sample-days" / f"{END}.json")["H1"]["date"] == END.isoformat()
    assert not (folder / "day-homes").exists()
    assert not (folder / "home-days").exists()


def test_explorer_files_on_request(setup, api: TestClient, tmp_path: Path) -> None:
    settings, config, _ = setup
    out = tmp_path / "data"
    index = export(settings, replace(config, export_explorer_files=True), out)
    headline = api.get("/headline").json()
    assert index.full_detail == [headline["run"]["id"], headline["baseline"]["id"]]
    run_id = headline["run"]["id"]
    folder = out / "runs" / run_id
    for day in [START, END]:  # March and April: one file per month
        month = read(folder / "day-homes" / f"{day:%Y-%m}.json")
        assert list(month) == [day.isoformat()]
        expected = rounded(api.get(f"/runs/{run_id}/days/{day}/homes").json(), DECIMALS)
        assert month[day.isoformat()] == columns(expected)
    home_days = read(folder / "home-days" / "H1" / f"{END:%Y-%m}.json")
    expected = rounded(api.get(f"/runs/{run_id}/homes/H1/days/{END}").json(), DECIMALS)
    assert home_days[END.isoformat()] == expected | {"slots": columns(expected["slots"])}


def test_scenarios_have_sample_days_only(setup) -> None:
    _, _, out = setup
    folder = out / "runs" / "battery-5kwh_solar-100_follow_plan"
    assert not (folder / "home-days").exists()
    sample = read(folder / "sample-days" / f"{END}.json")
    assert list(sample) == ["H1", "H2", "H3"]
    day = sample["H1"]
    fields, values = list(day["slots"]), list(day["slots"].values())
    rows = [dict(zip(fields, row, strict=True)) for row in zip(*values, strict=True)]
    HomeDay.model_validate(day | {"slots": rows})  # rebuilds the API shape
    assert len(rows) == 48
    assert read(folder / "homes.json")["homes"][0]["battery_capacity_kwh"] == 5.0


def test_export_refuses_a_partial_grid(setup, tmp_path: Path) -> None:
    settings, config, _ = setup
    more = replace(config, scenario_solar_shares=(0.0, 1.0))
    with pytest.raises(SystemExit, match="Scenarios not run yet"):
        export(settings, more, tmp_path / "data")


def test_partial_export_skips_missing_scenarios(setup, tmp_path: Path) -> None:
    settings, config, _ = setup
    more = replace(config, scenario_solar_shares=(0.0, 1.0))
    index = export(settings, more, tmp_path / "data", allow_partial=True)
    assert len(index.scenarios) == 2  # the two solar-100 scenarios that were run


def test_openapi_schema_includes_the_export_models() -> None:
    from api.openapi import schema

    schemas = schema()["components"]["schemas"]
    assert {"StaticIndex", "ScenarioRun", "Headline", "RunSummary"} <= set(schemas)
