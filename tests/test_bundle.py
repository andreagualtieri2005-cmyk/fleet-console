"""Local inputs bundle: covers the period, and a run from it matches a run from the network."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from test_run import Router, synthetic_consumption

from engine.bundle import build_bundle, inputs_from_bundle
from engine.config import SimConfig
from engine.run import load_inputs, simulate_and_write

START, END = date(2025, 3, 31), date(2025, 4, 1)


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> SimConfig:
    tmp = tmp_path_factory.mktemp("bundle")
    # Decays given, so replan needs no warm-up weather (the fixtures cover only a few days).
    return SimConfig(
        cache_dir=tmp / "cache", outputs_dir=tmp / "outputs", processed_dir=tmp / "p",
        intraday_load_error_decay=0.6, intraday_solar_error_decay=0.8,
    )  # fmt: skip


@pytest.fixture(scope="module")
def bundle(base: SimConfig, tmp_path_factory: pytest.TempPathFactory) -> pd.DataFrame:
    built = build_bundle(START, END, 0, base, Router())
    path = tmp_path_factory.mktemp("bundle") / "bundle.parquet"
    built.to_parquet(path)
    return pd.read_parquet(path)  # as the scenario workers read it


def test_bundle_covers_the_period(bundle: pd.DataFrame) -> None:
    assert bundle.index[0] == pd.Timestamp("2025-03-30 23:00", tz="UTC")  # local midnight, BST
    assert bundle["import_price_p_per_kwh"].notna().sum() == 2 * 48
    assert (
        bundle[["irradiance_actual_w_per_m2", "irradiance_forecast_w_per_m2"]].notna().all().all()
    )


@pytest.mark.parametrize("policy", ["follow_plan", "replan"])
def test_bundle_run_matches_network_run(
    base: SimConfig, bundle: pd.DataFrame, tmp_path: Path, policy: str
) -> None:
    config = replace(
        base, sim_start_date=START, sim_end_date=END, fleet_homes=3, forecast_window_weeks=1,
        execution_policy=policy,
    )  # fmt: skip
    consumption = synthetic_consumption(base)
    network = load_inputs(config, Router(), consumption)
    _, a = simulate_and_write(config, network, tmp_path / "network")
    _, b = simulate_and_write(config, inputs_from_bundle(bundle, consumption), tmp_path / "bundle")
    assert a["fleet"] == b["fleet"]
    pd.testing.assert_frame_equal(
        pd.read_parquet(tmp_path / "network" / "slots.parquet"),
        pd.read_parquet(tmp_path / "bundle" / "slots.parquet"),
    )
