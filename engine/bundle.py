"""Local inputs bundle: a period's prices and weather in one parquet file, for runs without network.

    python -m engine.bundle [--start 2025-01-01] [--end 2025-12-31] [--warmup-weeks 8]

Prices cover `start` to `end`; weather also covers the warm-up weeks before `start` (the
intraday solar error decay is estimated there). Used by the API's live sandbox.
"""

import argparse
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from engine.config import SimConfig
from engine.consumption import ConsumptionData
from engine.data.http import GetJson, make_http_get_json
from engine.data.octopus import get_prices
from engine.data.weather import get_actual_weather, get_day_ahead_irradiance
from engine.run import RunInputs

PRICE_COLUMNS = ["import_price_p_per_kwh", "export_price_p_per_kwh"]
WEATHER_COLUMNS = ["irradiance_actual_w_per_m2", "irradiance_forecast_w_per_m2"]


def bundle_path(config: SimConfig) -> Path:
    """Where the bundle lives: `processed_dir / inputs_bundle_name`."""
    return config.processed_dir / config.inputs_bundle_name


def build_bundle(
    start: date, end: date, warmup_weeks: int, config: SimConfig, get_json: GetJson
) -> pd.DataFrame:
    """One row per UTC slot from the warm-up start to `end`; prices are empty before `start`."""
    weather_start = start - timedelta(weeks=warmup_weeks)
    weather = pd.DataFrame(
        {
            "irradiance_actual_w_per_m2": get_actual_weather(weather_start, end, config, get_json)[
                "irradiance_w_per_m2"
            ],
            "irradiance_forecast_w_per_m2": get_day_ahead_irradiance(
                weather_start, end, config, get_json
            ),
        }
    )
    prices = get_prices(start, end, config, get_json)[PRICE_COLUMNS]
    bundle = weather.join(prices, how="left")
    bundle.index.name = "start_utc"
    bundle.attrs = {"start": str(start), "end": str(end), "warmup_weeks": warmup_weeks}
    return bundle


def bundle_range(bundle: pd.DataFrame) -> tuple[date, date, int]:
    """Simulation dates and warm-up weeks the bundle covers."""
    a = bundle.attrs
    return date.fromisoformat(a["start"]), date.fromisoformat(a["end"]), int(a["warmup_weeks"])


def inputs_from_bundle(bundle: pd.DataFrame, consumption: ConsumptionData) -> RunInputs:
    """Run inputs for any period inside the bundle (the simulation picks its own slots)."""
    return RunInputs(
        prices=bundle[PRICE_COLUMNS],
        irradiance_actual_w_per_m2=bundle["irradiance_actual_w_per_m2"],
        irradiance_forecast_w_per_m2=bundle["irradiance_forecast_w_per_m2"],
        consumption=consumption,
    )


def main(argv: list[str] | None = None) -> None:
    """CLI: build the bundle from the data clients (cached responses are reused)."""
    base = SimConfig()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--start", type=date.fromisoformat, default=base.sim_start_date)
    parser.add_argument("--end", type=date.fromisoformat, default=base.sim_end_date)
    parser.add_argument("--warmup-weeks", type=int, default=base.bundle_warmup_weeks)
    args = parser.parse_args(argv)
    config = replace(base, sim_start_date=args.start, sim_end_date=args.end)
    bundle = build_bundle(
        args.start, args.end, args.warmup_weeks, config, make_http_get_json(config)
    )
    path = bundle_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    bundle.to_parquet(path)
    print(f"{len(bundle)} slots, weather from {bundle.index[0]}, prices {args.start} to {args.end}")
    print(f"Bundle in {path}")


if __name__ == "__main__":
    main()
