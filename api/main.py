"""FastAPI app: saved runs (read-only) and the live sandbox.

Run locally with `make api`, then open http://localhost:8000/docs to try every endpoint.
"""

import multiprocessing
from collections.abc import AsyncIterator, Callable
from concurrent.futures import Executor, ProcessPoolExecutor
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from api import views
from api.models import (
    DayTotals,
    FleetComparison,
    Headline,
    HomeDay,
    HomeDayTotals,
    Homes,
    MonthTotals,
    RunInfo,
    RunSummary,
    SandboxLimits,
    SandboxStatus,
)
from api.sandbox import (
    Limits,
    SandboxBusy,
    SandboxRequest,
    SandboxRunner,
    check_request,
    default_limits,
    load_worker_inputs,
    sandbox_config,
)
from api.settings import Settings
from api.store import RunNotFound, RunOutdated, RunStore
from engine.config import SimConfig


def run_routes(store: RunStore, timezone: str) -> APIRouter:
    """Result endpoints for one run folder store (saved runs and sandbox runs alike)."""
    router = APIRouter()

    def meta(run_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        try:
            return store.meta(run_id)
        except RunNotFound:
            raise HTTPException(404, f"No run {run_id!r}") from None

    def run(run_id: str):
        try:
            return store.run(run_id)
        except RunNotFound:
            raise HTTPException(404, f"No run {run_id!r}") from None
        except RunOutdated as error:
            raise HTTPException(409, str(error)) from None

    @router.get("/{run_id}/summary")
    def summary(run_id: str) -> RunSummary:
        """Three bills, saving and regret over the whole run: fleet, with and without solar."""
        config, summary = meta(run_id)
        return views.run_summary(views.run_info(run_id, config, summary), summary)

    @router.get("/{run_id}/months")
    def months(
        run_id: str,
        solar: Annotated[
            bool | None, Query(description="true = solar homes only, false = without solar")
        ] = None,
    ) -> list[MonthTotals]:
        """Period totals month by month."""
        return views.months(run(run_id), solar)

    @router.get("/{run_id}/days")
    def days(run_id: str) -> list[DayTotals]:
        """Fleet bills per day, with the day's average import price."""
        return views.days(run(run_id))

    @router.get("/{run_id}/days/{day}/homes")
    def day_homes(run_id: str, day: date) -> list[HomeDayTotals]:
        """Every home's bills on one day."""
        result = views.day_homes(run(run_id), day)
        if result is None:
            raise HTTPException(404, f"No day {day} in run {run_id!r}")
        return result

    @router.get("/{run_id}/homes")
    def homes(run_id: str) -> Homes:
        """Each home's battery, solar and period totals."""
        return views.homes(run(run_id))

    @router.get("/{run_id}/homes/{home_id}/days/{day}")
    def home_day(run_id: str, home_id: str, day: date) -> HomeDay:
        """One home's day, half-hour by half-hour (local time)."""
        result = views.home_day(run(run_id), home_id, day, timezone)
        if result is None:
            raise HTTPException(404, f"No day {day} for home {home_id!r} in run {run_id!r}")
        return result

    return router


def create_app(
    settings: Settings | None = None,
    base_config: SimConfig | None = None,
    sandbox_executor: Callable[[], Executor] | None = None,
    sandbox_limits: Limits | None = None,
) -> FastAPI:
    """Build the app; settings default to the environment (`Settings.from_env`).

    The sandbox is on when there is an inputs bundle (`make sandbox-data`); tests pass their own
    executor factory and limits. Simulations run in one worker process that loads the inputs once.
    """
    settings = settings or Settings.from_env()
    base = base_config or SimConfig()
    store = RunStore(settings.results_dir)
    sandbox_store = RunStore(settings.sandbox_dir, max_loaded=16)
    limits = sandbox_limits or default_limits(base)

    def worker_process() -> Executor:
        spawn = multiprocessing.get_context("spawn")  # no forked copies of the API's threads
        return ProcessPoolExecutor(
            1, mp_context=spawn, initializer=load_worker_inputs, initargs=(base,)
        )

    runner = (
        SandboxRunner(
            settings.sandbox_dir,
            sandbox_executor or worker_process,
            settings.sandbox_max_queue,
            settings.sandbox_max_runs,
        )
        if limits is not None
        else None
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        if runner is not None:
            runner.shutdown()

    app = FastAPI(
        title="Fleet Console API",
        description="Simulated London home batteries on real Agile prices and weather. "
        "Simulation only: no real customer data.",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/runs")
    def list_runs() -> list[RunInfo]:
        """Every saved run, oldest first."""
        return [views.run_info(i, *store.meta(i)) for i in store.ids()]

    app.include_router(run_routes(store, base.timezone), prefix="/runs")

    comparison = {
        "start": str(settings.comparison_start),
        "end": str(settings.comparison_end),
        "homes": settings.comparison_homes,
    }

    @app.get("/headline")
    def headline() -> Headline:
        """The run the web app leads with (full year, best setup) and its baseline run."""
        result = views.headline(
            store,
            settings.headline_setup,
            settings.comparison_baseline,
            settings.headline_seed,
            **comparison,
        )
        if result is None:
            raise HTTPException(404, f"No {settings.headline_setup!r} run to lead with")
        return result

    @app.get("/comparisons/fleets")
    def fleets() -> FleetComparison:
        """Forecast windows and execution policies compared on several fleets (paired)."""
        result = views.fleet_comparison(
            settings.results_dir, settings.comparison_baseline, **comparison
        )
        if result is None:
            raise HTTPException(404, f"No {settings.comparison_baseline!r} runs to compare")
        return result

    def sandbox_on() -> tuple[SandboxRunner, Limits]:
        if runner is None or limits is None:
            raise HTTPException(503, "Sandbox is off: no inputs bundle (run `make sandbox-data`)")
        return runner, limits

    @app.get("/sandbox/limits")
    def sandbox_limits_() -> SandboxLimits:
        """What a sandbox run may ask for, and the defaults for the form."""
        _, lim = sandbox_on()
        return views.sandbox_limits(lim, SandboxRequest())

    @app.post("/sandbox/runs", status_code=202)
    def sandbox_submit(request: SandboxRequest) -> SandboxStatus:
        """Start a run (or find the same one already run): poll its status, then read results."""
        run_runner, lim = sandbox_on()
        errors = check_request(request, lim)
        if errors:
            raise HTTPException(422, errors)
        try:
            run_id = run_runner.submit(sandbox_config(request, base, lim))
        except SandboxBusy as error:
            raise HTTPException(503, str(error)) from None
        return sandbox_status(run_id)

    @app.get("/sandbox/runs/{run_id}")
    def sandbox_status(run_id: str) -> SandboxStatus:
        """queued (with place in queue), running, done or failed (with the error)."""
        run_runner, _ = sandbox_on()
        state = run_runner.status(run_id)
        if state is None:
            raise HTTPException(404, f"No sandbox run {run_id!r}")
        status, place, error = state
        info = None
        if status == "done":
            info = views.run_info(run_id, *sandbox_store.meta(run_id))
        return SandboxStatus(id=run_id, status=status, queue_place=place, error=error, run=info)

    app.include_router(run_routes(sandbox_store, base.timezone), prefix="/sandbox/runs")
    return app
