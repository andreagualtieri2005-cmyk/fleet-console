"""End-to-end CLI run on fixture prices and weather plus synthetic consumption (no live calls)."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from conftest import FakeOctopus, FakeOpenMeteo

from engine.config import SimConfig
from engine.consumption import ConsumptionData
from engine.run import main


def synthetic_consumption(config: SimConfig, n_homes: int = 6) -> ConsumptionData:
    slots = pd.date_range("2013-01-01", "2014-01-01", freq="30min", tz="UTC", inclusive="left")
    rng = np.random.default_rng(0)
    hour = slots.hour.to_numpy()
    base = 0.2 + 0.6 * ((hour >= 17) & (hour < 21))  # evening peak
    frames = [
        pd.DataFrame(
            {
                "household_id": f"MAC{i:03d}",
                "start_utc": slots,
                "energy_kwh": base * rng.uniform(0.5, 1.5) + rng.uniform(0, 0.1, len(slots)),
            }
        )
        for i in range(n_homes)
    ]
    return ConsumptionData.from_frame(pd.concat(frames), config)


class Router:
    """Sends each request to the fake API that serves its host."""

    def __init__(self) -> None:
        self.octopus, self.open_meteo = FakeOctopus.from_fixtures(), FakeOpenMeteo()

    def __call__(self, url: str, params: dict[str, Any] | None) -> dict[str, Any]:
        return (self.octopus if "octopus" in url else self.open_meteo)(url, params)


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    base = SimConfig(cache_dir=tmp_path / "cache", outputs_dir=tmp_path / "outputs")
    return main(
        ["--start", "2025-04-01", "--end", "2025-04-01", "--homes", "4", "--seed", "3"],
        base_config=base,
        get_json=Router(),
        consumption=synthetic_consumption(base),
    )


def test_cli_writes_all_outputs(run_dir: Path) -> None:
    for name in ["fleet.parquet", "daily.parquet", "slots.parquet", "config.json", "summary.json"]:
        assert (run_dir / name).exists()
    assert "follow_plan_h4_s3_w4" in run_dir.name
    daily = pd.read_parquet(run_dir / "daily.parquet")
    slots = pd.read_parquet(run_dir / "slots.parquet")
    assert len(daily) == 4 and daily["home_id"].is_unique
    assert len(slots) == 4 * 48
    config = json.loads((run_dir / "config.json").read_text())
    assert config["fleet_homes"] == 4 and config["sim_start_date"] == "2025-04-01"


def test_summary_adds_up(run_dir: Path) -> None:
    daily = pd.read_parquet(run_dir / "daily.parquet")
    summary = json.loads((run_dir / "summary.json").read_text())
    fleet = summary["fleet"]
    assert fleet["regret_gbp"] == pytest.approx(daily["regret_gbp"].sum())
    # Plan = cash paid minus the value of the charge gained over the run (not summed daily credits).
    home = daily.sort_values("date").groupby("home_id")
    stored_gbp = (
        (home["soc_end_kwh"].last() - home["soc_start_kwh"].first())
        * home["soc_value_p_per_kwh"].last()
    ).sum() / 100
    assert fleet["bill_plan_gbp"] == pytest.approx(
        daily["bill_plan_unadjusted_gbp"].sum() - stored_gbp
    )
    assert fleet["regret_gbp"] == pytest.approx(
        fleet["bill_plan_gbp"] - fleet["bill_hindsight_gbp"]
    )
    assert fleet["potential_saving_gbp"] == pytest.approx(
        fleet["bill_no_battery_gbp"] - fleet["bill_hindsight_gbp"]
    )
    assert fleet["bill_hindsight_gbp"] <= fleet["bill_no_battery_gbp"] + 1e-6


def test_soc_carries_over_days(tmp_path: Path) -> None:
    # 30 Mar (46 slots, clocks change) to 1 Apr: three days, SoC chained day to day.
    base = SimConfig(cache_dir=tmp_path / "cache", outputs_dir=tmp_path / "outputs")
    run_dir = main(
        ["--start", "2025-03-30", "--end", "2025-04-01", "--homes", "2"],
        base_config=base,
        get_json=Router(),
        consumption=synthetic_consumption(base),
    )
    daily = pd.read_parquet(run_dir / "daily.parquet").sort_values(["home_id", "date"])
    for _, home in daily.groupby("home_id"):
        np.testing.assert_allclose(home["soc_start_kwh"].iloc[1:], home["soc_end_kwh"].iloc[:-1])
    slots = pd.read_parquet(run_dir / "slots.parquet")
    assert len(slots) == 2 * (46 + 48 + 48)


def test_cli_replan_run(tmp_path: Path) -> None:
    base = SimConfig(
        cache_dir=tmp_path / "cache", outputs_dir=tmp_path / "outputs",
        intraday_load_error_decay=0.6, intraday_solar_error_decay=0.8,
    )  # fmt: skip
    run_dir = main(
        ["--start", "2025-04-01", "--end", "2025-04-01", "--homes", "2", "--policy", "replan",
         "--replan-every", "4"],
        base_config=base, get_json=Router(), consumption=synthetic_consumption(base),
    )  # fmt: skip
    assert run_dir.name.endswith("_replan_h2_s42_w4_r4")
    daily = pd.read_parquet(run_dir / "daily.parquet")
    assert (daily["replan_solves"] == 12).all()
    summary = json.loads((run_dir / "summary.json").read_text())
    assert summary["replan_solves"] == 24
    config = json.loads((run_dir / "config.json").read_text())
    assert config["intraday_load_error_decay"] == 0.6


def test_cli_replan_without_correction(tmp_path: Path) -> None:
    base = SimConfig(cache_dir=tmp_path / "cache", outputs_dir=tmp_path / "outputs")
    run_dir = main(
        ["--start", "2025-04-01", "--end", "2025-04-01", "--homes", "2", "--policy", "replan",
         "--replan-every", "8", "--no-correction"],
        base_config=base, get_json=Router(), consumption=synthetic_consumption(base),
    )  # fmt: skip
    assert run_dir.name.endswith("_r8_nc")
    assert json.loads((run_dir / "config.json").read_text())["intraday_correction"] is False
