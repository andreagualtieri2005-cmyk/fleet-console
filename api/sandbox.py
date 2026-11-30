"""Live sandbox: visitors' small runs, validated, queued on one worker and saved as run folders.

A run id is a fingerprint of the request and the engine settings, so the same request is served
from disk. Simulations run in a separate process (one at a time) so the API stays responsive.
"""

import hashlib
import json
import shutil
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Executor, Future
from concurrent.futures.process import BrokenProcessPool
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field, model_validator

from engine.bundle import bundle_path, bundle_range, inputs_from_bundle
from engine.config import SimConfig
from engine.consumption import ConsumptionData
from engine.run import RunInputs, simulate_and_write

Policy = Literal["follow_plan", "replan"]


@dataclass(frozen=True)
class Limits:
    """What a visitor may ask for (decided 2026-11-30, option A: worst case ~20 s on a laptop)."""

    first_date: date
    last_date: date
    max_days: int = 31
    max_homes: tuple[tuple[str, int], ...] = (("follow_plan", 10), ("replan", 3))
    windows_weeks: tuple[int, ...] = (1, 2, 4, 8)
    battery_capacity_kwh: tuple[float, float] = SimConfig.battery_capacity_kwh_range
    battery_power_kw: tuple[float, float] = SimConfig.battery_power_kw_range
    replan_every_slots: int = 4  # replan every 2 h, as in the headline runs

    def homes_for(self, policy: str) -> int:
        return dict(self.max_homes)[policy]


class SandboxRequest(BaseModel):
    """A visitor's run. Battery size: leave both empty for a mixed fleet, or set both."""

    homes: int = Field(5, ge=1)
    start_date: date = date(2025, 4, 7)
    end_date: date = date(2025, 4, 13)
    battery_capacity_kwh: float | None = None
    battery_power_kw: float | None = None
    solar_share: float = Field(0.5, ge=0.0, le=1.0)
    window_weeks: int = 4
    policy: Policy = "follow_plan"
    seed: int = Field(42, ge=0, le=2**31 - 1)

    @model_validator(mode="after")
    def _both_or_neither(self) -> "SandboxRequest":
        if (self.battery_capacity_kwh is None) != (self.battery_power_kw is None):
            raise ValueError("set both battery_capacity_kwh and battery_power_kw, or neither")
        return self


def check_request(request: SandboxRequest, limits: Limits) -> list[str]:
    """Every way the request breaks the limits (empty = fine)."""
    errors = []
    if request.end_date < request.start_date:
        errors.append("end_date is before start_date")
    if request.start_date < limits.first_date or request.end_date > limits.last_date:
        errors.append(f"dates must be between {limits.first_date} and {limits.last_date}")
    days = (request.end_date - request.start_date).days + 1
    if days > limits.max_days:
        errors.append(f"at most {limits.max_days} days, got {days}")
    if request.homes > limits.homes_for(request.policy):
        errors.append(f"{request.policy} allows at most {limits.homes_for(request.policy)} homes")
    if request.window_weeks not in limits.windows_weeks:
        errors.append(f"window_weeks must be one of {list(limits.windows_weeks)}")
    for name, bounds in [
        ("battery_capacity_kwh", limits.battery_capacity_kwh),
        ("battery_power_kw", limits.battery_power_kw),
    ]:
        value = getattr(request, name)
        if value is not None and not bounds[0] <= value <= bounds[1]:
            errors.append(f"{name} must be between {bounds[0]} and {bounds[1]}")
    return errors


def sandbox_config(request: SandboxRequest, base: SimConfig, limits: Limits) -> SimConfig:
    """Engine settings for the request (a fixed battery size is a range of one value)."""
    config = replace(
        base,
        sim_start_date=request.start_date,
        sim_end_date=request.end_date,
        fleet_homes=request.homes,
        fleet_seed=request.seed,
        solar_share=request.solar_share,
        forecast_window_weeks=request.window_weeks,
        execution_policy=request.policy,
        replan_every_slots=limits.replan_every_slots,
    )
    if request.battery_capacity_kwh is not None:
        config = replace(
            config,
            battery_capacity_kwh_range=(request.battery_capacity_kwh,) * 2,
            battery_power_kw_range=(request.battery_power_kw,) * 2,
        )
    return config


def run_id_for(config: SimConfig) -> str:
    """Fingerprint of every engine setting: same settings, same id (and same results)."""
    settings = json.dumps(asdict(config), sort_keys=True, default=str)
    return "sb-" + hashlib.sha256(settings.encode()).hexdigest()[:16]


# --- Worker side (runs in the worker process) ---------------------------------------------

_worker_inputs: RunInputs | None = None


def set_worker_inputs(inputs: RunInputs) -> None:
    """Worker initializer with ready-made inputs (tests)."""
    global _worker_inputs
    _worker_inputs = inputs


def load_worker_inputs(config: SimConfig) -> None:
    """Worker initializer: the local bundle and consumption data, read once per process."""
    bundle = pd.read_parquet(bundle_path(config))
    set_worker_inputs(inputs_from_bundle(bundle, ConsumptionData.load(config)))


def run_job(config: SimConfig, run_dir: Path) -> None:
    """Simulate into a temporary folder, then rename: readers never see a half-written run."""
    if _worker_inputs is None:
        raise RuntimeError("worker inputs not loaded")
    partial = run_dir.with_name(run_dir.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    simulate_and_write(config, _worker_inputs, partial)
    partial.rename(run_dir)


# --- API side ------------------------------------------------------------------------------

Status = Literal["queued", "running", "done", "failed"]


class SandboxBusy(RuntimeError):
    """The queue is full."""


@dataclass
class Job:
    future: Future
    error: str | None = None


class SandboxRunner:
    """Queues runs on an executor with one worker and tracks their status.

    Runs finish in submission order, so the oldest unfinished job is the one running.
    After each run the oldest run folders beyond `max_runs` are deleted. If the worker process
    dies, `new_executor` replaces it on the next submission.
    """

    def __init__(
        self,
        sandbox_dir: Path,
        new_executor: Callable[[], Executor],
        max_queue: int,
        max_runs: int,
        job: Callable[[SimConfig, Path], None] = run_job,
    ) -> None:
        self.sandbox_dir = sandbox_dir
        self.new_executor = new_executor
        self.executor = new_executor()
        self.max_queue = max_queue
        self.max_runs = max_runs
        self.job = job
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = Lock()

    def _done_on_disk(self, run_id: str) -> bool:
        return (self.sandbox_dir / run_id / "summary.json").is_file()

    def _pending(self) -> list[str]:
        return [i for i, j in self._jobs.items() if not j.future.done()]

    def submit(self, config: SimConfig) -> str:
        """Queue a run unless it exists or is already queued; returns its id."""
        run_id = run_id_for(config)
        with self._lock:
            if self._done_on_disk(run_id):
                return run_id
            job = self._jobs.get(run_id)
            if job and (not job.future.done() or job.error is None):
                return run_id
            if len(self._pending()) >= self.max_queue:
                raise SandboxBusy(f"{self.max_queue} runs are waiting; try again shortly")
            self.sandbox_dir.mkdir(parents=True, exist_ok=True)
            try:
                future = self.executor.submit(self.job, config, self.sandbox_dir / run_id)
            except BrokenProcessPool:
                self.executor = self.new_executor()
                future = self.executor.submit(self.job, config, self.sandbox_dir / run_id)
            self._jobs[run_id] = Job(future)
        future.add_done_callback(lambda f, run_id=run_id: self._finished(run_id, f))
        return run_id

    def _finished(self, run_id: str, future: Future) -> None:
        with self._lock:
            error = future.exception()
            if error is not None:
                self._jobs[run_id].error = f"{type(error).__name__}: {error}"
            else:
                self._jobs.pop(run_id, None)  # its folder is now the record
                self._prune()

    def _prune(self) -> None:
        runs = sorted(
            (d for d in self.sandbox_dir.iterdir() if d.is_dir() and d.name.startswith("sb-")),
            key=lambda d: d.stat().st_mtime,
        )
        for old in runs[: max(0, len(runs) - self.max_runs)]:
            shutil.rmtree(old, ignore_errors=True)

    def shutdown(self) -> None:
        """Stop the worker; queued runs are dropped."""
        self.executor.shutdown(wait=False, cancel_futures=True)

    def status(self, run_id: str) -> tuple[Status, int | None, str | None] | None:
        """(status, place in queue when queued, error when failed); None if unknown."""
        with self._lock:
            job = self._jobs.get(run_id)
            if job is None:
                return ("done", None, None) if self._done_on_disk(run_id) else None
            if job.future.done():
                if job.error:
                    return "failed", None, job.error
                return "done", None, None
            pending = self._pending()
            place = pending.index(run_id)
            return ("running", None, None) if place == 0 else ("queued", place, None)


def default_limits(base: SimConfig) -> Limits | None:
    """Limits from the bundle's range, or None when there is no bundle (sandbox off)."""
    path = bundle_path(base)
    if not path.is_file():
        return None
    start, end, _ = bundle_range(pd.read_parquet(path, columns=[]))
    return Limits(first_date=start, last_date=end)
