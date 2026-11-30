"""API endpoints on small synthetic run folders written by the real CLI (no network)."""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_run import Router, synthetic_consumption

from api.main import create_app
from api.settings import Settings
from engine.config import SimConfig
from engine.results import latest_run, load_run, monthly_table
from engine.run import main

START, END = "2025-03-31", "2025-04-01"


@pytest.fixture(scope="module")
def outputs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp = tmp_path_factory.mktemp("api")
    base = SimConfig(cache_dir=tmp / "cache", outputs_dir=tmp / "outputs")
    consumption = synthetic_consumption(base)
    runs = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 2)]  # (seed, window); seed 3 lacks window 1
    for seed, window in runs:
        main(
            ["--start", START, "--end", END, "--homes", "3", "--seed", str(seed),
             "--window", str(window)],
            base_config=base, get_json=Router(), consumption=consumption,
        )  # fmt: skip
    return tmp / "outputs"


@pytest.fixture(scope="module")
def client(outputs: Path) -> TestClient:
    settings = Settings(
        results_dir=outputs,
        comparison_start=date.fromisoformat(START),
        comparison_end=date.fromisoformat(END),
        comparison_homes=3,
        comparison_baseline="follow_plan, 1 wk",
        headline_setup="follow_plan, 2 wk",
        headline_seed=3,
    )
    return TestClient(create_app(settings))


@pytest.fixture(scope="module")
def run_id(client: TestClient) -> str:
    return next(
        r["id"] for r in client.get("/runs").json() if r["seed"] == 1 and r["window_weeks"] == 1
    )


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_list_runs(client: TestClient) -> None:
    runs = client.get("/runs").json()
    assert len(runs) == 5
    first = runs[0]
    assert first["label"] == "follow_plan, 1 wk"
    assert first["replan_every_slots"] is None
    assert (first["start_date"], first["end_date"], first["days"]) == (START, END, 2)


def test_incomplete_folders_are_not_listed(outputs: Path) -> None:
    (outputs / "half_written").mkdir()
    (outputs / "half_written" / "config.json").write_text("{}")
    client = TestClient(create_app(Settings(results_dir=outputs)))
    assert "half_written" not in [r["id"] for r in client.get("/runs").json()]
    assert client.get("/runs/half_written/summary").status_code == 404
    (outputs / "half_written" / "config.json").unlink()
    (outputs / "half_written").rmdir()


def test_summary_matches_saved_totals(client: TestClient, outputs: Path, run_id: str) -> None:
    body = client.get(f"/runs/{run_id}/summary").json()
    saved = load_run(outputs / run_id).summary
    groups = {g["group"]: g for g in body["groups"]}
    assert groups["fleet"]["homes"] == 3
    assert groups["fleet"]["saving_gbp"] == pytest.approx(saved["fleet"]["saving_gbp"])
    assert groups["fleet"]["regret_share"] == pytest.approx(
        saved["fleet"]["regret_share_of_potential"]
    )
    homes = sum(g["homes"] for k, g in groups.items() if k != "fleet")
    assert homes == 3


def test_months_match_results(client: TestClient, outputs: Path, run_id: str) -> None:
    body = client.get(f"/runs/{run_id}/months").json()
    table = monthly_table(load_run(outputs / run_id))
    assert [m["month"] for m in body] == [3, 4]
    assert [m["saving_gbp"] for m in body] == pytest.approx(list(table["saving_gbp"]))
    solar = client.get(f"/runs/{run_id}/months", params={"solar": "true"}).json()
    no_solar = client.get(f"/runs/{run_id}/months", params={"solar": "false"}).json()
    split = [a["regret_gbp"] + b["regret_gbp"] for a, b in zip(solar, no_solar, strict=True)]
    assert split == pytest.approx([m["regret_gbp"] for m in body])


def test_days_and_homes(client: TestClient, run_id: str) -> None:
    days = client.get(f"/runs/{run_id}/days").json()
    assert [d["date"] for d in days] == [START, END]
    body = client.get(f"/runs/{run_id}/homes").json()
    assert len(body["homes"]) == 3
    total_regret = sum(h["regret_gbp"] for h in body["homes"])
    assert total_regret == pytest.approx(sum(d["regret_gbp"] for d in days))
    worst = body["highest_regret_day"]
    assert worst["regret_gbp"] == pytest.approx(
        max(h for h in _home_day_regrets(client, run_id, body["homes"]))
    )


def _home_day_regrets(client: TestClient, run_id: str, homes: list[dict]) -> list[float]:
    return [
        client.get(f"/runs/{run_id}/homes/{h['home_id']}/days/{day}").json()["regret_gbp"]
        for h in homes
        for day in [START, END]
    ]


def test_day_homes_match_home_days(client: TestClient, run_id: str) -> None:
    rows = client.get(f"/runs/{run_id}/days/{END}/homes").json()
    assert [r["home_id"] for r in rows] == ["H1", "H2", "H3"]
    home = client.get(f"/runs/{run_id}/homes/H2/days/{END}").json()
    assert rows[1]["bill_plan_gbp"] == pytest.approx(home["bill_plan_gbp"])
    assert rows[1]["regret_gbp"] == pytest.approx(home["regret_gbp"])
    day = next(d for d in client.get(f"/runs/{run_id}/days").json() if d["date"] == END)
    assert sum(r["saving_gbp"] for r in rows) == pytest.approx(day["saving_gbp"])
    assert client.get(f"/runs/{run_id}/days/2025-05-01/homes").status_code == 404


def test_headline_run_and_baseline(client: TestClient) -> None:
    body = client.get("/headline").json()
    assert (body["run"]["label"], body["run"]["seed"]) == ("follow_plan, 2 wk", 3)
    assert body["baseline"] is None  # seed 3 has no baseline run
    assert client.get(f"/runs/{body['run']['id']}/summary").status_code == 200


def test_headline_with_baseline(outputs: Path) -> None:
    settings = Settings(
        results_dir=outputs,
        comparison_start=date.fromisoformat(START),
        comparison_end=date.fromisoformat(END),
        comparison_homes=3,
        comparison_baseline="follow_plan, 1 wk",
        headline_setup="follow_plan, 2 wk",
        headline_seed=1,
    )
    body = TestClient(create_app(settings)).get("/headline").json()
    assert body["baseline"]["label"] == "follow_plan, 1 wk"
    assert body["baseline"]["seed"] == 1
    no_runs = Settings(results_dir=outputs, headline_setup="replan every 2 h, 8 wk")
    assert TestClient(create_app(no_runs)).get("/headline").status_code == 404


def test_home_day_in_local_time(client: TestClient, run_id: str) -> None:
    body = client.get(f"/runs/{run_id}/homes/H1/days/{END}").json()
    slots = body["slots"]
    assert len(slots) == 48
    assert slots[0]["start_local"] == f"{END}T00:00:00+01:00"  # BST: midnight London time
    assert body["soc_end_kwh"] == pytest.approx(slots[-1]["soc_kwh"])


def test_errors(client: TestClient, run_id: str) -> None:
    assert client.get("/runs/nope/summary").status_code == 404
    assert client.get("/runs/nope/days").status_code == 404
    assert client.get("/runs/..%2F..%2Fetc/summary").status_code == 404
    assert client.get(f"/runs/{run_id}/homes/H99/days/{END}").status_code == 404
    assert client.get(f"/runs/{run_id}/homes/H1/days/2025-05-01").status_code == 404
    assert client.get(f"/runs/{run_id}/homes/H1/days/yesterday").status_code == 422


def test_fleet_comparison_is_paired(client: TestClient, outputs: Path) -> None:
    body = client.get("/comparisons/fleets").json()
    assert body["seeds"] == [1, 2]  # seed 3 has no baseline run
    (diff,) = body["differences"]
    assert diff["setup"] == "follow_plan, 2 wk"
    assert diff["fleets"] == 2
    shares = {}
    for seed in [1, 2]:
        for window in [1, 2]:
            summary = load_run(latest_run(outputs, seed=seed, window=window)).summary
            shares[seed, window] = summary["fleet"]["regret_share_of_potential"]
    expected = [shares[s, 2] - shares[s, 1] for s in [1, 2]]
    assert diff["regret_share_mean"] == pytest.approx(sum(expected) / 2)
    assert diff["regret_share_min"] == pytest.approx(min(expected))


def test_no_baseline_gives_404(outputs: Path) -> None:
    settings = Settings(results_dir=outputs, comparison_baseline="replan every 2 h, 4 wk")
    assert TestClient(create_app(settings)).get("/comparisons/fleets").status_code == 404


def test_cors_allows_the_frontend(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLEET_RESULTS_DIR", "/srv/runs")
    monkeypatch.setenv("FLEET_CORS_ORIGINS", "https://a.example, https://b.example")
    settings = Settings.from_env()
    assert settings.results_dir == Path("/srv/runs")
    assert settings.cors_origins == ("https://a.example", "https://b.example")


def test_outdated_run_gives_409(outputs: Path, run_id: str, tmp_path: Path) -> None:
    import shutil

    import pandas as pd

    old = tmp_path / run_id
    shutil.copytree(outputs / run_id, old)
    daily = pd.read_parquet(old / "daily.parquet").drop(columns=["soc_value_p_per_kwh"])
    daily.to_parquet(old / "daily.parquet", index=False)
    client = TestClient(create_app(Settings(results_dir=tmp_path)))
    response = client.get(f"/runs/{run_id}/months")
    assert response.status_code == 409
    assert "re-run" in response.json()["detail"]
