"""FastAPI app: saved runs, read-only.

Run locally with `make api`, then open http://localhost:8000/docs to try every endpoint. The
deployed site does not call it: it reads the same answers from the static export (`make export`).
"""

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
)
from api.settings import Settings
from api.store import RunNotFound, RunOutdated, RunStore
from engine.config import SimConfig


def run_routes(store: RunStore, timezone: str) -> APIRouter:
    """Result endpoints for the run folders in `store`."""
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


def create_app(settings: Settings | None = None, base_config: SimConfig | None = None) -> FastAPI:
    """Build the app; settings default to the environment (`Settings.from_env`)."""
    settings = settings or Settings.from_env()
    base = base_config or SimConfig()
    store = RunStore(settings.results_dir)

    app = FastAPI(
        title="Fleet Console API",
        description="Simulated London home batteries on real Agile prices and weather. "
        "Simulation only: no real customer data.",
        version="0.3.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET"],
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

    return app
