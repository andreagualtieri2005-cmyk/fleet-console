"""Inputs bundle and live sandbox: limits, ids, queue, worker and endpoints (no network)."""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path
from threading import Event

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_run import Router, synthetic_consumption

from api.main import create_app
from api.sandbox import (
    Limits,
    SandboxBusy,
    SandboxRequest,
    SandboxRunner,
    check_request,
    run_id_for,
    sandbox_config,
    set_worker_inputs,
)
from api.settings import Settings
from engine.bundle import build_bundle, bundle_range, inputs_from_bundle
from engine.config import SimConfig
from engine.run import load_inputs, simulate_and_write

START, END = date(2025, 3, 31), date(2025, 4, 1)
LIMITS = Limits(first_date=START, last_date=END, windows_weeks=(1, 2))
REQUEST = SandboxRequest(homes=3, start_date=START, end_date=END, window_weeks=1)


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> SimConfig:
    tmp = tmp_path_factory.mktemp("sandbox")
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
    return pd.read_parquet(path)  # as the worker reads it


@pytest.fixture(scope="module")
def inputs(base: SimConfig, bundle: pd.DataFrame):
    return inputs_from_bundle(bundle, synthetic_consumption(base))


def thread_worker(inputs) -> ThreadPoolExecutor:
    return ThreadPoolExecutor(1, initializer=set_worker_inputs, initargs=(inputs,))


def wait_done(runner: SandboxRunner, run_id: str) -> tuple:
    for _ in range(200):
        state = runner.status(run_id)
        if state and state[0] in ("done", "failed"):
            return state
        time.sleep(0.05)
    raise AssertionError("run did not finish")


# --- Bundle -----------------------------------------------------------------------------------


def test_bundle_covers_the_period(bundle: pd.DataFrame) -> None:
    assert bundle_range(bundle) == (START, END, 0)
    assert bundle.index[0] == pd.Timestamp("2025-03-30 23:00", tz="UTC")  # local midnight, BST
    assert bundle["import_price_p_per_kwh"].notna().sum() == 2 * 48
    assert (
        bundle[["irradiance_actual_w_per_m2", "irradiance_forecast_w_per_m2"]].notna().all().all()
    )


@pytest.mark.parametrize("policy", ["follow_plan", "replan"])
def test_bundle_run_matches_network_run(
    base: SimConfig, inputs, tmp_path: Path, policy: str
) -> None:
    config = replace(
        base, sim_start_date=START, sim_end_date=END, fleet_homes=3, forecast_window_weeks=1,
        execution_policy=policy,
    )  # fmt: skip
    network = load_inputs(config, Router(), inputs.consumption)
    _, a = simulate_and_write(config, network, tmp_path / "network")
    _, b = simulate_and_write(config, inputs, tmp_path / "bundle")
    assert a["fleet"] == b["fleet"]
    pd.testing.assert_frame_equal(
        pd.read_parquet(tmp_path / "network" / "slots.parquet"),
        pd.read_parquet(tmp_path / "bundle" / "slots.parquet"),
    )


# --- Requests ---------------------------------------------------------------------------------


def test_valid_request_passes() -> None:
    assert check_request(REQUEST, LIMITS) == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"end_date": date(2025, 3, 30)}, "before start_date"),
        ({"start_date": date(2025, 3, 1)}, "dates must be between"),
        ({"homes": 11}, "at most 10 homes"),
        ({"homes": 4, "policy": "replan"}, "replan allows at most 3 homes"),
        ({"window_weeks": 4}, "window_weeks must be one of"),
        ({"battery_capacity_kwh": 20.0, "battery_power_kw": 3.0}, "battery_capacity_kwh must be"),
    ],
)
def test_requests_outside_limits_are_refused(change: dict, message: str) -> None:
    errors = check_request(REQUEST.model_copy(update=change), LIMITS)
    assert any(message in e for e in errors), errors


def test_too_many_days() -> None:
    limits = replace(LIMITS, last_date=date(2025, 12, 31))
    long = REQUEST.model_copy(update={"end_date": date(2025, 5, 1)})
    assert any("at most 31 days" in e for e in check_request(long, limits))


def test_battery_size_needs_both_values() -> None:
    with pytest.raises(ValueError, match="both"):
        SandboxRequest(battery_capacity_kwh=9.5)


def test_config_and_ids(base: SimConfig) -> None:
    fixed = REQUEST.model_copy(update={"battery_capacity_kwh": 9.5, "battery_power_kw": 3.6})
    config = sandbox_config(fixed, base, LIMITS)
    assert config.battery_capacity_kwh_range == (9.5, 9.5)
    assert (config.fleet_homes, config.sim_start_date, config.forecast_window_weeks) == (
        3,
        START,
        1,
    )
    assert run_id_for(config) == run_id_for(sandbox_config(fixed, base, LIMITS))
    assert run_id_for(config) != run_id_for(sandbox_config(REQUEST, base, LIMITS))
    assert run_id_for(config) != run_id_for(replace(config, round_trip_efficiency=0.85))


# --- Runner -----------------------------------------------------------------------------------


def test_runner_runs_once_and_reuses(base: SimConfig, inputs, tmp_path: Path) -> None:
    runner = SandboxRunner(tmp_path, lambda: thread_worker(inputs), max_queue=5, max_runs=10)
    config = sandbox_config(REQUEST, base, LIMITS)
    run_id = runner.submit(config)
    assert wait_done(runner, run_id) == ("done", None, None)
    assert (tmp_path / run_id / "summary.json").is_file()
    assert not list(tmp_path.glob("*.partial"))
    assert runner.submit(config) == run_id  # served from disk, nothing queued
    assert runner._jobs == {}
    assert runner.status("sb-unknown") is None


def test_queue_order_and_busy(base: SimConfig, tmp_path: Path) -> None:
    release = Event()

    def blocked(config: SimConfig, run_dir: Path) -> None:
        release.wait(5)
        run_dir.mkdir()
        (run_dir / "summary.json").write_text("{}")

    runner = SandboxRunner(
        tmp_path, lambda: ThreadPoolExecutor(1), max_queue=2, max_runs=10, job=blocked
    )
    ids = [runner.submit(replace(base, fleet_seed=s)) for s in (1, 2)]
    time.sleep(0.05)
    assert runner.status(ids[0]) == ("running", None, None)
    assert runner.status(ids[1]) == ("queued", 1, None)
    assert runner.submit(replace(base, fleet_seed=1)) == ids[0]  # same run: no new job
    with pytest.raises(SandboxBusy):
        runner.submit(replace(base, fleet_seed=3))
    release.set()
    assert wait_done(runner, ids[1])[0] == "done"
    runner.shutdown()


def test_failed_run_reports_and_can_retry(base: SimConfig, tmp_path: Path) -> None:
    calls = []

    def flaky(config: SimConfig, run_dir: Path) -> None:
        calls.append(run_dir)
        if len(calls) == 1:
            raise ValueError("Optimiser status: TimeLimit")
        run_dir.mkdir()
        (run_dir / "summary.json").write_text("{}")

    runner = SandboxRunner(tmp_path, lambda: ThreadPoolExecutor(1), 5, 10, job=flaky)
    run_id = runner.submit(base)
    assert wait_done(runner, run_id) == ("failed", None, "ValueError: Optimiser status: TimeLimit")
    assert runner.submit(base) == run_id
    assert wait_done(runner, run_id) == ("done", None, None)


def test_old_runs_are_pruned(base: SimConfig, inputs, tmp_path: Path) -> None:
    runner = SandboxRunner(tmp_path, lambda: thread_worker(inputs), max_queue=5, max_runs=1)
    first = runner.submit(sandbox_config(REQUEST, base, LIMITS))
    wait_done(runner, first)
    second = runner.submit(sandbox_config(REQUEST.model_copy(update={"seed": 7}), base, LIMITS))
    wait_done(runner, second)
    assert [d.name for d in tmp_path.iterdir()] == [second]


# --- Endpoints --------------------------------------------------------------------------------


@pytest.fixture
def client(base: SimConfig, inputs, tmp_path: Path) -> TestClient:
    settings = Settings(results_dir=tmp_path / "runs", sandbox_dir=tmp_path / "sandbox")
    app = create_app(settings, base, lambda: thread_worker(inputs), LIMITS)
    return TestClient(app)


def poll(client: TestClient, run_id: str) -> dict:
    for _ in range(200):
        body = client.get(f"/sandbox/runs/{run_id}").json()
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def test_sandbox_endpoints(client: TestClient) -> None:
    limits = client.get("/sandbox/limits").json()
    assert (limits["max_homes_follow_plan"], limits["max_homes_replan"]) == (10, 3)
    response = client.post("/sandbox/runs", json=REQUEST.model_dump(mode="json"))
    assert response.status_code == 202
    body = poll(client, response.json()["id"])
    assert body["status"] == "done"
    assert (body["run"]["homes"], body["run"]["days"]) == (3, 2)
    run_id = body["id"]
    summary = client.get(f"/sandbox/runs/{run_id}/summary").json()
    assert summary["groups"][0]["homes"] == 3
    days = client.get(f"/sandbox/runs/{run_id}/days").json()
    assert len(days) == 2
    home = client.get(f"/sandbox/runs/{run_id}/homes").json()["homes"][0]["home_id"]
    slots = client.get(f"/sandbox/runs/{run_id}/homes/{home}/days/{END}").json()["slots"]
    assert len(slots) == 48
    assert client.get(f"/runs/{run_id}/summary").status_code == 404  # saved runs are separate


def test_sandbox_refuses_with_reasons(client: TestClient) -> None:
    body = REQUEST.model_copy(update={"homes": 5, "policy": "replan"}).model_dump(mode="json")
    response = client.post("/sandbox/runs", json=body)
    assert response.status_code == 422
    assert response.json()["detail"] == ["replan allows at most 3 homes"]
    assert client.post("/sandbox/runs", json={"seed": -1}).status_code == 422
    assert client.get("/sandbox/runs/sb-nope").status_code == 404


def test_sandbox_off_without_bundle(tmp_path: Path) -> None:
    base = SimConfig(processed_dir=tmp_path / "empty")
    client = TestClient(create_app(Settings(results_dir=tmp_path), base))
    assert client.get("/sandbox/limits").status_code == 503
    assert client.post("/sandbox/runs", json={}).status_code == 503
    assert client.get("/health").status_code == 200
