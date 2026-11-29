"""Open-Meteo weather: actual irradiance and the day-ahead irradiance forecast.

- Actual: Historical Weather API (`weather_actual_model`).
- Day-ahead: Previous Runs API (`weather_forecast_model`). For each hour t,
  `<variable>_previous_dayN` is the value from the model run made N x 24 h before t; we treat
  `t - N days` as that forecast's issue time. For planning day D we use the freshest lead issued at
  or before the plan time.

Open-Meteo hourly radiation is the mean over the *preceding* hour: the value labelled T covers
[T - 1 h, T). Each half-hour slot takes the mean of the hour it falls in (energy is unchanged).
Responses are cached per API, model and UTC month under `cache_dir/open-meteo/`.

Run `python -m engine.data.weather [--start YYYY-MM-DD] [--end YYYY-MM-DD]` to fill the cache.
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from engine.clock import plan_time_utc, slots_utc
from engine.config import SimConfig
from engine.data.http import GetJson, make_http_get_json

IRRADIANCE = "shortwave_radiation"
TEMPERATURE = "temperature_2m"
HOUR = timedelta(hours=1)


# --- Day-ahead lead selection (strict cutoff at the plan time) ---


def forecast_issue_time_utc(target_utc: datetime, lead_days: int) -> datetime:
    """Issue time of the `previous_day{lead_days}` forecast for hour `target_utc`."""
    return target_utc - timedelta(days=lead_days)


def day_ahead_lead_days(target_utc: datetime, day: date, config: SimConfig) -> int:
    """Freshest lead (from `config.forecast_lead_days`) issued at or before the plan time for `day`.

    Raises ValueError if no configured lead was issued in time.
    """
    plan_utc = plan_time_utc(day, config)
    for lead in sorted(config.forecast_lead_days):
        if forecast_issue_time_utc(target_utc, lead) <= plan_utc:
            return lead
    raise ValueError(f"No forecast lead in {config.forecast_lead_days} issued by {plan_utc}")


def select_day_ahead(
    targets_utc: Sequence[datetime],
    values_by_lead: Mapping[int, Sequence[float]],
    day: date,
    config: SimConfig,
) -> list[float]:
    """Pick, for each hour of `day`, the value from the freshest lead issued by the plan time.

    `values_by_lead[n][i]` is the `previous_day{n}` value for `targets_utc[i]`.
    """
    return [
        values_by_lead[day_ahead_lead_days(t, day, config)][i] for i, t in enumerate(targets_utc)
    ]


# --- Fetching and caching ---


def _month_start(moment: datetime) -> datetime:
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _next_month(month_start: datetime) -> datetime:
    return (month_start + timedelta(days=32)).replace(day=1)


def fetch_hourly_month(
    url: str,
    model: str,
    variables: Sequence[str],
    month_start: datetime,
    get_json: GetJson,
    config: SimConfig,
    now: datetime,
) -> dict[str, list]:
    """Hourly values for one UTC month: {"time": [...], variable: [...]}.

    Cached once the month ended at least `openmeteo_cache_after_days` ago.
    """
    api = "archive" if url == config.openmeteo_archive_url else "previous-runs"
    cache_path = config.cache_dir / "open-meteo" / api / model / f"{month_start:%Y-%m}.json"
    if cache_path.exists():
        return json.loads(cache_path.read_text())

    month_end = _next_month(month_start)
    response = get_json(
        url,
        {
            "latitude": config.weather_latitude,
            "longitude": config.weather_longitude,
            "models": model,
            "hourly": ",".join(variables),
            "start_date": f"{month_start:%Y-%m-%d}",
            "end_date": f"{month_end - timedelta(days=1):%Y-%m-%d}",
            "timezone": "UTC",
        },
    )
    hourly = response["hourly"]
    if month_end + timedelta(days=config.openmeteo_cache_after_days) <= now:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(hourly))
    return hourly


def hourly_frame(
    url: str,
    model: str,
    variables: Sequence[str],
    labels: pd.DatetimeIndex,
    get_json: GetJson,
    config: SimConfig,
    now: datetime,
) -> pd.DataFrame:
    """Hourly values at exactly `labels` (UTC hour ends). Raises ValueError on gaps or nulls."""
    months = sorted({_month_start(t.to_pydatetime()) for t in labels})
    frames = []
    for month in months:
        hourly = fetch_hourly_month(url, model, variables, month, get_json, config, now)
        frame = pd.DataFrame({v: hourly[v] for v in variables}, dtype=float)
        frame.index = pd.to_datetime(hourly["time"], utc=True)
        frames.append(frame)
    combined = pd.concat(frames)
    combined = combined[~combined.index.duplicated()].reindex(labels)
    missing = combined.isna().any(axis=1)
    if missing.any():
        raise ValueError(
            f"{model}: {int(missing.sum())} hours missing, first {labels[missing][0].isoformat()}"
        )
    return combined


def hour_labels(slots: Sequence[datetime]) -> pd.DatetimeIndex:
    """Open-Meteo label (end of the hour) of the hour containing each slot start."""
    return pd.DatetimeIndex(slots).floor("h") + HOUR


def to_slots(hourly: pd.Series, slots: Sequence[datetime]) -> pd.Series:
    """Give each slot the mean of the hour it falls in."""
    values = hourly.reindex(hour_labels(slots)).to_numpy()
    return pd.Series(values, index=pd.DatetimeIndex(slots, name="start_utc"), name=hourly.name)


# --- Public API ---


def get_actual_weather(
    start: date, end: date, config: SimConfig, get_json: GetJson, now: datetime | None = None
) -> pd.DataFrame:
    """Actual irradiance (W/m2) and temperature (C) per slot for local dates `start` to `end`."""
    now = now or datetime.now(UTC)
    slots = slots_utc(start, end, config)
    labels = hour_labels(slots).unique()
    hourly = hourly_frame(
        config.openmeteo_archive_url,
        config.weather_actual_model,
        [IRRADIANCE, TEMPERATURE],
        labels,
        get_json,
        config,
        now,
    )
    return pd.DataFrame(
        {
            "irradiance_w_per_m2": to_slots(hourly[IRRADIANCE], slots),
            "temperature_c": to_slots(hourly[TEMPERATURE], slots),
        }
    )


def get_day_ahead_irradiance(
    start: date, end: date, config: SimConfig, get_json: GetJson, now: datetime | None = None
) -> pd.Series:
    """Day-ahead irradiance forecast (W/m2) per slot for local dates `start` to `end`.

    Each day uses only forecasts issued by its plan time (`previous_day1`, else `previous_day2`).
    """
    now = now or datetime.now(UTC)
    leads = sorted(config.forecast_lead_days)
    variables = [f"{IRRADIANCE}_previous_day{n}" for n in leads]
    all_slots = slots_utc(start, end, config)
    hourly = hourly_frame(
        config.openmeteo_previous_runs_url,
        config.weather_forecast_model,
        variables,
        hour_labels(all_slots).unique(),
        get_json,
        config,
        now,
    )

    parts = []
    day = start
    while day <= end:
        slots = slots_utc(day, day, config)
        labels = hour_labels(slots).unique()
        chosen = select_day_ahead(
            list(labels.to_pydatetime()),
            {n: hourly.loc[labels, v].tolist() for n, v in zip(leads, variables, strict=True)},
            day,
            config,
        )
        parts.append(to_slots(pd.Series(chosen, index=labels, name="irradiance_w_per_m2"), slots))
        day += timedelta(days=1)
    return pd.concat(parts)


def main(argv: list[str] | None = None) -> None:
    """CLI: fetch actual weather and day-ahead forecasts into the cache and print a summary."""
    config = SimConfig()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--start", type=date.fromisoformat, default=config.warmup_start_date)
    parser.add_argument("--end", type=date.fromisoformat, default=config.sim_end_date)
    args = parser.parse_args(argv)

    get_json: GetJson = make_http_get_json(config)
    actual = get_actual_weather(args.start, args.end, config, get_json)
    forecast = get_day_ahead_irradiance(args.start, args.end, config, get_json)
    hours = config.slot_minutes / 60
    daily = (
        pd.DataFrame(
            {
                "actual_kwh_per_m2": actual["irradiance_w_per_m2"] * hours / 1000,
                "forecast_kwh_per_m2": forecast * hours / 1000,
            }
        )
        .resample("D")
        .sum()
    )
    mae = (daily["forecast_kwh_per_m2"] - daily["actual_kwh_per_m2"]).abs().mean()
    cache = config.cache_dir / "open-meteo"
    print(f"{len(actual)} slots, {args.start} to {args.end}; cache in {cache}/")
    print(daily.describe().round(2).to_string())
    print(f"Daily forecast MAE: {mae:.2f} kWh/m2 (UTC days)")


if __name__ == "__main__":
    main()
