"""Scenario grid: every battery x solar share x policy on the headline fleet, run in parallel.

    python -m engine.scenarios [--jobs 6] [--list]

Each scenario is a normal run folder in `scenarios_dir/<scenario id>/`. Finished scenarios are
skipped, so the command can be re-run after an interruption. Inputs come from the local bundle
(`make sandbox-data`), so parallel runs make no network calls.
"""

import argparse
import shutil
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

from engine.bundle import bundle_path, inputs_from_bundle
from engine.config import SimConfig
from engine.consumption import ConsumptionData
from engine.run import RunInputs, simulate_and_write

RUN_FILES = ["config.json", "summary.json", "fleet.parquet", "daily.parquet", "slots.parquet"]


@dataclass(frozen=True)
class Scenario:
    """One point of the grid. `battery` None = mixed fleet, else (capacity kWh, power kW)."""

    battery: tuple[float, float] | None
    solar_share: float
    policy: str

    @property
    def id(self) -> str:
        """Readable, stable folder name, e.g. `battery-9.5kwh_solar-50_replan`."""
        battery = "mixed" if self.battery is None else f"{self.battery[0]:g}kwh"
        return f"battery-{battery}_solar-{round(self.solar_share * 100)}_{self.policy}"


def scenarios(config: SimConfig) -> list[Scenario]:
    """Every combination of the grid in `config`, in a stable order."""
    return [
        Scenario(battery, solar_share, policy)
        for battery in config.scenario_batteries
        for solar_share in config.scenario_solar_shares
        for policy in config.scenario_policies
    ]


def scenario_config(base: SimConfig, scenario: Scenario) -> SimConfig:
    """Engine settings for a scenario: `base` with its battery, solar share, policy and window.

    A fixed battery size is a range of one value, so the fleet draws the same households and
    panel sizes for every scenario (same seed): only the visitor's setting changes.
    """
    config = replace(
        base,
        solar_share=scenario.solar_share,
        execution_policy=scenario.policy,
        forecast_window_weeks=base.scenario_window_weeks,
    )
    if scenario.battery is not None:
        capacity_kwh, power_kw = scenario.battery
        config = replace(
            config,
            battery_capacity_kwh_range=(capacity_kwh, capacity_kwh),
            battery_power_kw_range=(power_kw, power_kw),
        )
    return config


def is_complete(run_dir: Path) -> bool:
    """A finished run folder (written by `run_scenario`, which renames only when done)."""
    return all((run_dir / f).is_file() for f in RUN_FILES)


_inputs: RunInputs | None = None


def _load_inputs(config: SimConfig) -> None:
    """Worker initializer: bundle and consumption, read once per process."""
    global _inputs
    bundle = pd.read_parquet(bundle_path(config))
    _inputs = inputs_from_bundle(bundle, ConsumptionData.load(config))


def run_scenario(config: SimConfig, run_dir: Path, inputs: RunInputs | None = None) -> str:
    """Simulate one scenario into a temporary folder, then rename it into place."""
    inputs = inputs or _inputs
    if inputs is None:
        raise RuntimeError("worker inputs not loaded")
    partial = run_dir.with_name(run_dir.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    simulate_and_write(config, inputs, partial)
    partial.rename(run_dir)
    return run_dir.name


def pending(base: SimConfig) -> list[tuple[SimConfig, Path]]:
    """Scenarios without a finished run folder, with their config and target folder."""
    todo = []
    for scenario in scenarios(base):
        run_dir = base.scenarios_dir / scenario.id
        if not is_complete(run_dir):
            todo.append((scenario_config(base, scenario), run_dir))
    return todo


def main(argv: list[str] | None = None) -> None:
    """CLI: run the pending scenarios, `--jobs` at a time."""
    base = SimConfig()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--list", action="store_true", help="show the grid and what is done")
    args = parser.parse_args(argv)
    todo = pending(base)
    if args.list:
        waiting = {run_dir.name for _, run_dir in todo}
        for scenario in scenarios(base):
            print(f"{'todo' if scenario.id in waiting else 'done'}  {scenario.id}")
        return
    base.scenarios_dir.mkdir(parents=True, exist_ok=True)
    # replan runs are ~4x slower: start them first so the slowest finish is not last in line
    todo.sort(key=lambda item: item[0].execution_policy != "replan")
    print(f"{len(todo)} scenario(s) to run, {args.jobs} at a time")
    with ProcessPoolExecutor(args.jobs, initializer=_load_inputs, initargs=(base,)) as pool:
        futures = {pool.submit(run_scenario, c, d): d.name for c, d in todo}
        failed = []
        for future in as_completed(futures):
            try:
                print(f"done: {future.result()}", flush=True)
            except Exception as error:  # one failed run must not hide the others
                failed.append(futures[future])
                print(f"failed: {futures[future]}: {error!r}", flush=True)
    if failed:
        raise SystemExit(f"{len(failed)} scenario(s) failed; run again to retry them")


if __name__ == "__main__":
    main()
