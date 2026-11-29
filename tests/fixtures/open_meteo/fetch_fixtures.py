"""Regenerate the Open-Meteo test fixtures from the live API (run by hand, never by tests).

    uv run python tests/fixtures/open_meteo/fetch_fixtures.py

Saves real hourly responses for 29 Mar - 2 Apr 2025 (UTC days): covers the 30 Mar clock change,
the March/April month boundary and a normal April day.
"""

import json
from pathlib import Path

import requests

from engine.config import SimConfig

HERE = Path(__file__).parent
CONFIG = SimConfig()
COMMON = {
    "latitude": CONFIG.weather_latitude,
    "longitude": CONFIG.weather_longitude,
    "start_date": "2025-03-29",
    "end_date": "2025-04-02",
    "timezone": "UTC",
}
REQUESTS = {
    "archive.json": (
        CONFIG.openmeteo_archive_url,
        {
            **COMMON,
            "models": CONFIG.weather_actual_model,
            "hourly": "shortwave_radiation,temperature_2m",
        },
    ),
    "previous_runs.json": (
        CONFIG.openmeteo_previous_runs_url,
        {
            **COMMON,
            "models": CONFIG.weather_forecast_model,
            "hourly": "shortwave_radiation_previous_day1,shortwave_radiation_previous_day2",
        },
    ),
}


def main() -> None:
    for name, (url, params) in REQUESTS.items():
        r = requests.get(url, params=params, timeout=30)
        r.raise_for_status()
        (HERE / name).write_text(json.dumps(r.json()["hourly"], indent=0))
        print(name)


if __name__ == "__main__":
    main()
