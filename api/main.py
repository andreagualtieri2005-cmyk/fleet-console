"""FastAPI app: read-only endpoints over saved runs.

Run locally with `make api`, then open http://localhost:8000/docs to try every endpoint.
"""

from datetime import date
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from api import views
from api.models import DayTotals, FleetComparison, HomeDay, Homes, MonthTotals, RunInfo, RunSummary
from api.settings import Settings
from api.store import RunNotFound, RunOutdated, RunStore
from engine.config import SimConfig


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app; settings default to the environment (`Settings.from_env`)."""
    settings = settings or Settings.from_env()
    store = RunStore(settings.results_dir)
    timezone = SimConfig.timezone
    app = FastAPI(
        title="Fleet Console API",
        description="Simulated London home batteries on real Agile prices and weather. "
        "Simulation only: no real customer data.",
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET"]
    )

    def run_or_404(run_id: str):
        try:
            return store.run(run_id)
        except RunNotFound:
            raise HTTPException(404, f"No run {run_id!r}") from None
        except RunOutdated as error:
            raise HTTPException(409, str(error)) from None

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/runs")
    def list_runs() -> list[RunInfo]:
        """Every saved run, oldest first."""
        return [views.run_info(i, *store.meta(i)) for i in store.ids()]

    @app.get("/runs/{run_id}/summary")
    def summary(run_id: str) -> RunSummary:
        """Three bills, saving and regret over the whole run: fleet, with and without solar."""
        try:
            config, summary = store.meta(run_id)
        except RunNotFound:
            raise HTTPException(404, f"No run {run_id!r}") from None
        return views.run_summary(views.run_info(run_id, config, summary), summary)

    @app.get("/runs/{run_id}/months")
    def months(
        run_id: str,
        solar: Annotated[
            bool | None, Query(description="true = solar homes only, false = without solar")
        ] = None,
    ) -> list[MonthTotals]:
        """Period totals month by month."""
        return views.months(run_or_404(run_id), solar)

    @app.get("/runs/{run_id}/days")
    def days(run_id: str) -> list[DayTotals]:
        """Fleet bills per day, with the day's average import price."""
        return views.days(run_or_404(run_id))

    @app.get("/runs/{run_id}/homes")
    def homes(run_id: str) -> Homes:
        """Each home's battery, solar and period totals."""
        return views.homes(run_or_404(run_id))

    @app.get("/runs/{run_id}/homes/{home_id}/days/{day}")
    def home_day(run_id: str, home_id: str, day: date) -> HomeDay:
        """One home's day, half-hour by half-hour (local time)."""
        result = views.home_day(run_or_404(run_id), home_id, day, timezone)
        if result is None:
            raise HTTPException(404, f"No day {day} for home {home_id!r} in run {run_id!r}")
        return result

    @app.get("/comparisons/fleets")
    def fleets() -> FleetComparison:
        """Forecast windows and execution policies compared on several fleets (paired)."""
        result = views.fleet_comparison(
            settings.results_dir,
            settings.comparison_baseline,
            start=str(settings.comparison_start),
            end=str(settings.comparison_end),
            homes=settings.comparison_homes,
        )
        if result is None:
            raise HTTPException(404, f"No {settings.comparison_baseline!r} runs to compare")
        return result

    return app
