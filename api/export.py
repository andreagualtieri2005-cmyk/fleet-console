"""Static export: the API's answers as JSON files, so the web app needs no server.

    python -m api.export [--out web/public/data]

Reads the headline and baseline runs from `outputs/` and the scenario grid from
`outputs/scenarios/` (`python -m engine.scenarios`). Writes, under `--out`:

    index.json                                  StaticIndex: headline, comparison, scenarios
    runs/<id>/summary.json, months.json,        as GET /runs/<id>/summary, /months, /days,
             days.json, homes.json              /homes
    runs/<id>/sample-days/<date>.json           {home id: HomeDay} on each sample day

and, only with `export_explorer_files` (no page reads them since the site became one page):

    runs/<id>/day-homes/<YYYY-MM>.json          {date: every home's bills, as columns}
    runs/<id>/home-days/<home>/<YYYY-MM>.json   {date: HomeDay}, headline and baseline only

Shapes are the API models, except that tables of rows (a day's homes, a HomeDay's slots) are
written as columns, {field: [values]}, which is ~4x smaller than repeating every field name.
Files are grouped by month so a visitor downloads only what they open. Floats are rounded to
`export_decimals`.
"""

import argparse
import json
import shutil
from collections.abc import Iterable
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel

from api import views
from api.models import RunInfo, ScenarioRun, StaticIndex
from api.settings import Settings
from api.store import RunStore
from engine.config import SimConfig
from engine.results import Run, load_run
from engine.scenarios import is_complete, scenarios


def rounded(value: Any, decimals: int) -> Any:
    """`value` (JSON-ready) with every float rounded; -0.0 becomes 0.0."""
    if isinstance(value, float):
        return round(value, decimals) + 0.0
    if isinstance(value, dict):
        return {k: rounded(v, decimals) for k, v in value.items()}
    if isinstance(value, list):
        return [rounded(v, decimals) for v in value]
    return value


def columns(rows: list[dict[str, Any]]) -> dict[str, list[Any]]:
    """Rows as columns: [{a: 1, b: 2}, {a: 3, b: 4}] -> {a: [1, 3], b: [2, 4]}."""
    fields = list(rows[0]) if rows else []
    return {f: [row[f] for row in rows] for f in fields}


def home_day_columns(home_day: BaseModel | None) -> dict[str, Any] | None:
    """A HomeDay with its slots as columns."""
    if home_day is None:
        return None
    data = home_day.model_dump(mode="json")
    return data | {"slots": columns(data["slots"])}


def _json(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [_json(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json(v) for k, v in value.items()}
    return value


def write_json(path: Path, value: Any, decimals: int) -> None:
    """Compact JSON (no spaces), floats rounded."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rounded(_json(value), decimals), separators=(",", ":")))


def _dates(run: Run) -> pd.Series:
    return pd.to_datetime(run.daily["date"]).dt.date


def _month(day: date) -> str:
    return f"{day:%Y-%m}"


def _subset(run: Run, home_ids: Iterable[str], days: Iterable[date]) -> Run:
    """The run cut to some homes and days (so per-home-day lookups scan a small table)."""
    homes, days = set(home_ids), set(days)

    def cut(frame: pd.DataFrame) -> pd.DataFrame:
        when = pd.to_datetime(frame["date"]).dt.date
        return frame[frame["home_id"].isin(homes) & when.isin(days)]

    return replace(run, daily=cut(run.daily), slots=cut(run.slots))


def export_run(
    run: Run,
    info: RunInfo,
    out: Path,
    sample_days: Iterable[date],
    full_detail: bool,
    day_homes: bool,
    timezone: str,
    decimals: int,
) -> None:
    """Every file of one run under `out/runs/<id>/`; `day_homes` and `full_detail` add the
    explorer's files (every home's bills per day; every half-hour of every day)."""
    folder = out / "runs" / info.id
    write_json(folder / "summary.json", views.run_summary(info, run.summary), decimals)
    write_json(folder / "months.json", views.months(run, None), decimals)
    write_json(folder / "days.json", views.days(run), decimals)
    write_json(folder / "homes.json", views.homes(run), decimals)

    days = sorted(set(_dates(run)))
    home_ids = list(run.fleet["home_id"])
    by_month: dict[str, list[date]] = {}
    for day in days:
        by_month.setdefault(_month(day), []).append(day)

    for month, month_days in by_month.items() if day_homes else []:
        write_json(
            folder / "day-homes" / f"{month}.json",
            {d.isoformat(): columns(_json(views.day_homes(run, d))) for d in month_days},
            decimals,
        )

    for day in sorted(set(sample_days) & set(days)):
        part = _subset(run, home_ids, [day])
        write_json(
            folder / "sample-days" / f"{day.isoformat()}.json",
            {h: home_day_columns(views.home_day(part, h, day, timezone)) for h in home_ids},
            decimals,
        )

    if full_detail:
        for home_id in home_ids:
            for month, month_days in by_month.items():
                part = _subset(run, [home_id], month_days)
                write_json(
                    folder / "home-days" / home_id / f"{month}.json",
                    {
                        d.isoformat(): home_day_columns(views.home_day(part, home_id, d, timezone))
                        for d in month_days
                    },
                    decimals,
                )


def _scenario_run(scenario, info: RunInfo, summary: dict[str, Any]) -> ScenarioRun:
    capacity, power = scenario.battery if scenario.battery is not None else (None, None)
    return ScenarioRun(
        id=info.id,
        battery_capacity_kwh=capacity,
        battery_power_kw=power,
        solar_share=scenario.solar_share,
        policy=scenario.policy,
        summary=views.run_summary(info, summary),
    )


def export(
    settings: Settings, config: SimConfig, out: Path, allow_partial: bool = False
) -> StaticIndex:
    """Write the whole static export to `out` (replaced) and return its index.

    Fails if the headline run or any scenario is missing: a partial export would show a grid
    with holes. `allow_partial` skips missing scenarios instead (local preview only).
    """
    comparison = {
        "start": str(settings.comparison_start),
        "end": str(settings.comparison_end),
        "homes": settings.comparison_homes,
    }
    store = RunStore(settings.results_dir)
    headline = views.headline(
        store,
        settings.headline_setup,
        settings.comparison_baseline,
        settings.headline_seed,
        **comparison,
    )
    if headline is None:
        raise SystemExit(f"No {settings.headline_setup!r} run in {settings.results_dir}")
    missing = [s.id for s in scenarios(config) if not is_complete(config.scenarios_dir / s.id)]
    if missing and not allow_partial:
        raise SystemExit(f"Scenarios not run yet ({len(missing)}): run python -m engine.scenarios")

    shutil.rmtree(out, ignore_errors=True)
    decimals, timezone = config.export_decimals, config.timezone
    sample_days = list(config.scenario_sample_days)
    explorer = config.export_explorer_files
    runs, full = [], []
    for info in [headline.run, headline.baseline]:
        if info is None:
            continue
        run = load_run(settings.results_dir / info.id)
        export_run(run, info, out, sample_days, explorer, explorer, timezone, decimals)
        runs.append(info)
        if explorer:
            full.append(info.id)

    grid = []
    for scenario in scenarios(config):
        if scenario.id in missing:
            continue
        run = load_run(config.scenarios_dir / scenario.id)
        info = views.run_info(scenario.id, run.config, run.summary)
        export_run(run, info, out, sample_days, False, explorer, timezone, decimals)
        runs.append(info)
        grid.append(_scenario_run(scenario, info, run.summary))

    index = StaticIndex(
        headline=headline,
        comparison=views.fleet_comparison(
            settings.results_dir, settings.comparison_baseline, **comparison
        ),
        runs=runs,
        full_detail=full,
        sample_days=sample_days,
        scenario_window_weeks=config.scenario_window_weeks,
        scenarios=grid,
    )
    write_json(out / "index.json", index, decimals)
    return index


def main(argv: list[str] | None = None) -> None:
    """CLI: export to `--out` (default `export_dir`) and print what was written."""
    config = SimConfig()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=config.export_dir)
    parser.add_argument(
        "--allow-partial", action="store_true", help="skip unfinished scenarios (preview only)"
    )
    args = parser.parse_args(argv)
    index = export(Settings.from_env(), config, args.out, args.allow_partial)
    files = [p for p in args.out.rglob("*.json")]
    size_mb = sum(p.stat().st_size for p in files) / 1e6
    print(f"{len(index.runs)} runs, {len(files)} files, {size_mb:.1f} MB in {args.out}/")
    expected = len(scenarios(config))
    if len(index.scenarios) < expected:
        print(f"Partial: {len(index.scenarios)} of {expected} scenarios (do not deploy)")


if __name__ == "__main__":
    main()
