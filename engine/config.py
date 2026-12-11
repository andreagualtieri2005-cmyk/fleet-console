"""Simulation parameters.

Every tunable number in the engine lives here (no magic numbers elsewhere).
Parameters are added as each module is built. Engine functions take a `SimConfig` argument.
"""

from dataclasses import dataclass
from datetime import date, time
from pathlib import Path

MINUTES_PER_HOUR = 60  # a unit conversion, not a parameter


@dataclass(frozen=True)
class SimConfig:
    """Parameters for one simulation run."""

    # --- Time ---
    # Local time zone for days, plan time and display (timestamps are UTC internally).
    timezone: str = "Europe/London"
    # Length of one settlement slot (Agile prices are half-hourly).
    slot_minutes: int = 30
    # Day D is planned on day D-1 at this local time (Octopus publishes day D prices ~16:00).
    # No forecast issued after this moment may be used for planning.
    plan_time_local: time = time(16, 30)

    # --- Simulation period (local dates, inclusive) ---
    # Warm-up is derived: the `forecast_window_weeks` before the start (consumption history only).
    sim_start_date: date = date(2025, 1, 1)
    sim_end_date: date = date(2025, 12, 31)

    # --- Consumption forecast ---
    # Forecast = mean of the same weekday over this many previous weeks.
    forecast_window_weeks: int = 4
    load_forecast_method: str = "same_weekday_mean"  # key in engine.consumption.FORECASTERS

    # --- Weather (Open-Meteo) ---
    # Single location for the whole fleet in v0: central London.
    weather_latitude: float = 51.5074
    weather_longitude: float = -0.1278
    openmeteo_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"
    openmeteo_previous_runs_url: str = "https://previous-runs-api.open-meteo.com/v1/forecast"
    # Actual weather: ECMWF IFS analysis (archive default for London, pinned for reproducibility).
    weather_actual_model: str = "ecmwf_ifs"
    # Day-ahead forecasts: ECMWF IFS 0.25 deg, complete day1 and day2 runs from one model.
    weather_forecast_model: str = "ecmwf_ifs025"
    # Open-Meteo Previous Runs leads tried for day-ahead forecasts, freshest first.
    forecast_lead_days: tuple[int, ...] = (1, 2)
    # Hours from a forecast run's start to its open data being downloadable (ECMWF 0.25 deg open
    # data: day 1-2 steps of the 00 UTC run ~06:00 UTC in real time, plus ~2 h for open data).
    forecast_publish_delay_hours: float = 8.0
    # Cache a month only this long after it ends (the archive lags real time by a few days).
    openmeteo_cache_after_days: int = 7

    # --- Solar ---
    # Share of panel nameplate output reaching the home (inverter, wiring, temperature, soiling).
    performance_ratio: float = 0.8

    # --- Octopus prices ---
    octopus_base_url: str = "https://api.octopus.energy/v1"
    # Distribution region letter in tariff codes (C = London).
    octopus_region: str = "C"
    # Home Agile products: code starts with this prefix and has no business marker.
    octopus_agile_prefix: str = "AGILE-"
    octopus_business_marker: str = "-BB-"
    # Max page size accepted by the Octopus API.
    octopus_page_size: int = 1500

    # --- Fleet (seeded: same seed = same fleet) ---
    fleet_homes: int = 20
    fleet_seed: int = 42
    battery_capacity_kwh_range: tuple[float, float] = (5.0, 13.5)
    battery_power_kw_range: tuple[float, float] = (2.5, 5.0)
    solar_share: float = 0.5  # probability a home has solar panels
    solar_kwp_range: tuple[float, float] = (3.0, 5.0)
    fleet_size_decimals: int = 1  # sizes rounded like product specs (e.g. 9.5 kWh, 3.6 kW)

    # --- Battery and grid ---
    round_trip_efficiency: float = 0.9  # split evenly: eta_charge = eta_discharge = sqrt(0.9)
    soc_min_share: float = 0.10  # lowest allowed state of charge, as a share of capacity
    # SoC on the first simulated day; also the reference level that caps the end-of-day rule.
    soc_start_share: float = 0.50
    export_limit_kw: float = 3.68  # typical UK domestic export limit (G98)
    import_limit_kw: float = 23.0  # 100 A supply at 230 V; also bounds the optimiser's binaries
    wear_cost_p_per_kwh: float = 0.0  # cost per kWh discharged (v2)

    # --- Optimiser and execution ---
    solver_time_limit_s: float = 30.0
    # one thread per solve: parallel runs use processes; threaded solves oversubscribed the CPU
    solver_threads: int = 1
    execution_policy: str = "follow_plan"  # key in engine.execute.POLICIES
    # replan: re-optimise the rest of the day every this many slots (4 = every 2 h; 1 = 30 min).
    replan_every_slots: int = 4
    # replan: shift the remaining forecasts by the last finished slot's error, fading per slot.
    intraday_correction: bool = True
    # Cap on the measured error decay per slot, so a correction never persists forever.
    intraday_max_error_decay: float = 0.99
    # Fade per slot (AR(1) of forecast errors). None = estimate from the warm-up days.
    intraday_load_error_decay: float | None = None
    intraday_solar_error_decay: float | None = None

    # --- Scenario grid (precomputed runs the static web app lets visitors switch between) ---
    # Every combination of battery x solar share x policy runs on the same fleet seed, homes and
    # period as the headline, so scenarios differ only in the setting a visitor changed.
    # Battery: None = mixed fleet (sizes drawn from the ranges above); otherwise one
    # (capacity kWh, power kW) for every home, from small to large common home batteries.
    scenario_batteries: tuple[tuple[float, float] | None, ...] = (
        None, (5.0, 2.5), (9.5, 3.6), (13.5, 5.0),
    )  # fmt: skip
    scenario_solar_shares: tuple[float, ...] = (0.0, 0.5, 1.0)
    scenario_policies: tuple[str, ...] = ("follow_plan", "replan")
    scenario_window_weeks: int = 8  # the best forecast window in the step 13 comparison
    # Days whose half-hours are exported for every scenario (local dates, picked from 2025 data):
    # the winter price spike (highest mean and peak price), the day with the lowest prices
    # (negative from midnight to mid-afternoon) and the sunniest day of the year.
    scenario_sample_days: tuple[date, ...] = (
        date(2025, 1, 10), date(2025, 5, 25), date(2025, 6, 19),
    )  # fmt: skip
    scenarios_dir: Path = Path("outputs/scenarios")
    # Static export for the web app (`python -m api.export`): folder and decimals kept in JSON
    # (3 decimals: 1 Wh, 0.001p and £0.001, below anything a chart or table shows).
    export_dir: Path = Path("web/public/data")
    export_decimals: int = 3

    # --- Low Carbon London consumption ---
    lcl_download_url: str = (
        "https://data.london.gov.uk/download/vqm0d/04feba67-f1a3-4563-98d0-f3071e3d56d1/"
        "Partitioned%20LCL%20Data.zip"
    )
    lcl_zip_name: str = "Partitioned LCL Data.zip"
    lcl_zip_bytes: int = 795_722_689  # size served by the London Datastore (checked 2026-11-29)
    lcl_tariff_group: str = "Std"  # the ToU group was on an experimental tariff in 2013
    lcl_year: int = 2013
    lcl_households: int = 200
    lcl_min_coverage: float = 0.98  # share of the year's slots with a valid reading
    lcl_max_kwh_per_slot: float = 10.0  # above this a half-hour reading is a meter error (20 kW)
    lcl_interpolate_max_slots: int = 2  # longer gaps are filled from the same slot a week earlier
    lcl_seed: int = 42
    lcl_csv_chunk_rows: int = 2_000_000

    # --- I/O ---
    cache_dir: Path = Path("data/cache")
    raw_dir: Path = Path("data/raw")
    processed_dir: Path = Path("data/processed")
    outputs_dir: Path = Path("outputs")
    # Local prices + weather for network-free runs (`python -m engine.bundle`), in processed_dir.
    inputs_bundle_name: str = "inputs_bundle.parquet"
    bundle_warmup_weeks: int = 8  # weather history before the start: covers the longest window
    http_timeout_s: float = 30.0
    download_chunk_bytes: int = 1 << 20

    @property
    def slot_hours(self) -> float:
        """Length of one settlement slot in hours (kWh per slot = kW x slot_hours)."""
        return self.slot_minutes / MINUTES_PER_HOUR
