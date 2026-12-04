# Data, forecasts and solar

All sources are free and need no API key. Each source gets a small client module with results **cached to disk**
(`data/cache/`, gitignored) so nothing is downloaded twice. Tests use small saved fixtures, never live calls.

## 1. Electricity prices: Octopus Energy public API
- Base: `https://api.octopus.energy/v1/`
- Import: Agile. Export: Agile Outgoing. Half-hourly, p/kWh (import incl. VAT).
- Product codes change over time (a new Agile version every so often). Discover them via `/products/` and handle date
  ranges that span more than one product version.
- Unit rates: `/products/{product_code}/electricity-tariffs/{tariff_code}/standard-unit-rates/`
  with `tariff_code = E-1R-{product_code}-{region}`. Region: `C` (London).
- Day D prices are published around 16:00 on day D-1 and never change afterwards.
- Implemented in `engine/data/octopus.py`. Per slot, use the **home** Agile product on sale at that moment (exclude
  business `-BB-` codes; newest `available_from` if two overlap). 2025 is covered by `AGILE-24-10-01` (import) and
  `AGILE-OUTGOING-19-05-13` (export); the last import version change was 1 Oct 2024 (from `AGILE-24-04-03`).
- Import uses `value_inc_vat`; export has no VAT (`inc == exc`). Observed Mar-Apr 2025: import -5.1 to 46.6 p/kWh,
  export 0 to 22.6 p/kWh (export never negative).
- Cache: `data/cache/octopus/<tariff>/<YYYY-MM>.json`, written only once the UTC month is complete.
- A local day has 48 slots, or 46/50 on clock-change days (e.g. 30 Mar 2025 has 46).

## 2. Household consumption: Low Carbon London (UK Power Networks)
- Dataset: "Smart Meter Energy Consumption Data in London Households" (London Datastore). Half-hourly kWh,
  ~5,500 London households, ~Nov 2011 to Feb 2014.
- **Use only the standard-tariff group ("Std").** The "ToU" group was on an experimental dynamic tariff in 2013, which changed its behaviour.
- The full file is large. The loader extracts a **subset** (e.g. 200 households with good 2013 coverage), cleans it
  (missing values, duplicates, obvious meter errors) and saves parquet to `data/processed/`.
- Source: https://data.london.gov.uk/dataset/smartmeter-energy-use-data-in-london-households, file
  "Partitioned LCL Data.zip" (796 MB, 168 CSVs, ~8.5 GB unzipped). Licence **CC BY 4.0** (credit UK Power Networks /
  London Datastore). Download is automated (`engine/data/lcl.py`); the CSVs are read straight from the zip.
- Columns: `LCLid, stdorToU, DateTime, KWH/hh (per half hour)`. **Timestamps are UTC and mark the start of each
  half-hour** (checked: 48 readings on 31 Mar 2013, and the weekday morning ramp moves by 1 h in timestamp terms at both
  2013 clock changes). Values contain `Null`; ~0.1% exact duplicate rows.
- Subset: households with >= 98% valid 2013 slots (4,005 of 4,411 Std), seeded random 200. Output
  `data/processed/lcl_2013.parquet` (`household_id, start_utc, energy_kwh`, 17,520 slots per home) plus
  `lcl_2013_households.parquet` (coverage and filled-slot counts per home).
- Cleaning: drop duplicates and off-grid timestamps; negative or > 10 kWh per half-hour = missing; gaps of <= 2 slots
  interpolated, longer gaps copied from the same slot a week earlier (or later). Result: median home has 1 interpolated
  slot; worst case one week copied from the previous week.
- Sanity: median 8.5 kWh/day (~3,100 kWh/yr, close to a typical UK home), p90 18 kWh/day.

### Mapping 2013 consumption onto simulation dates
For each simulation date `d`, use the 2013 date with the **same weekday** and the **closest day of year** to `d`.
Known limitation: bank holidays won't align. Document it.
- Implemented in `engine/data/date_mapping.py: map_to_lcl_date`. "Closest" is measured around the calendar, so late
  December can map to early January 2013 (e.g. Wed 31 Dec 2025 -> Wed 2 Jan 2013): at most 4 days away, and a day and
  the 8 weeks before it always map to distinct 2013 days (tested), so a forecast never sees its target day's data.
- Take the mapped day by **local** time (local midnight to local midnight, converted to UTC), so the household's routine
  lines up with the simulation day's clock. 2013's clock-change days (31 Mar, 27 Oct) have 46/50 local slots, like
  2025's.

## 3. Weather and irradiance: Open-Meteo
- Implemented in `engine/data/weather.py`; cached per API, model and UTC month in `data/cache/open-meteo/` (only once a
  month ended 7+ days ago, as the archive lags real time).
- **Models are pinned** (config): actual = `ecmwf_ifs`, forecast = `ecmwf_ifs025`. Open-Meteo's default (`best_match`)
  uses the UK Met Office model for London, which has **no** `previous_day2`; the default then silently mixes in another
  model for day2. ECMWF has complete day1 and day2.
- **Actual** weather: Historical Weather API (`archive-api.open-meteo.com`). For London its default is ECMWF IFS analysis,
  i.e. model output close to the forecast model's own analysis, not ground measurements. April 2025 daily error vs
  actual: ECMWF same-day 0.10, day1 0.28, day2 0.53 kWh/m². Forecast errors are likely somewhat understated vs reality.
- **Day-ahead forecast:** Previous Runs API (`previous-runs-api.open-meteo.com/v1/forecast`), variable
  `shortwave_radiation_previous_day1` = the value predicted 24 h before each hour, i.e. from a run *started* ~24 h
  before it. Available from January 2024.
  Verified 2026-11-26: present for London with no gaps over 3 Mar - 30 Apr 2025.
  Not the Historical Forecast API: that one stitches together very short-range forecasts, so it is far more accurate than
  anything known the day before.
  - A run is only downloadable hours after it starts: ECMWF disseminates the day 1-2 steps of the 00 UTC run by
    ~06:00 UTC, and the 0.25° open data `ecmwf_ifs025` comes ~2 h later (Open-Meteo's ECMWF page). So a `dayN` value
    for hour T counts as issued at T - N days + `forecast_publish_delay_hours` (8 h), taking the run as started
    exactly N days before (the freshest reading).
  - The offset is per hour, so for hours whose `day1` value was published after the plan time (`plan_time_local`,
    default 16:30 on D-1), i.e. labels after ~07:30 UTC (BST) or ~08:30 UTC (GMT) on day D, use
    `shortwave_radiation_previous_day2` instead (`engine/data/weather.py: select_day_ahead`). In practice almost all
    daylight hours plan on `day2`. Fetch both leads.
  - Fallback `forecast = actual + realistic noise` only if a future period lacks data, and only after asking.
- Variable: `shortwave_radiation` (W/m²). Location: central London
  (single location in v0).
- **Hourly → half-hourly:** Open-Meteo radiation labelled T is the mean over the *preceding* hour [T-1h, T) (confirmed:
  non-zero at 19:00 UTC on 1 Apr 2025, after the 18:35 sunset). Both half-hours of that hour take its mean: energy is
  conserved and nothing shifts (interpolating would move sunshine by 30 min). The day-ahead cutoff applies to labels.

## 4. Consumption forecast rule (v0)
> Forecast for half-hour `h` on day `D` = average consumption at half-hour `h` on the same weekday over the previous 4 weeks.

- Parameter `forecast_window_weeks` (default 4). Compare 1, 2, 4 and 8 by regret.
- **Warm-up:** the simulation loads the 4 weeks before the start date as history; results are reported from the start date only.
  Warm-up is derived (`engine/consumption.py: warmup_start`): `forecast_window_weeks` x 7 days before the start, e.g.
  4-31 Mar 2025 for the 4-week window. It needs consumption only (always available via the 2013 mapping), not prices or
  weather.
- Implemented in `engine/consumption.py`. Interface: `LoadForecaster(data, day, config) -> DataFrame` (rows = slots of
  `day`, columns = homes; 46/48/50 rows), selected by `load_forecast_method`. Vectorised over homes.
- History = each past day's own **actual** (mapped) load, aligned by local clock time; on clock-change days a repeated
  hour reuses the first occurrence and a missing hour reuses the previous slot.
- First results (April 2025, 200 homes, 10.2 kWh/home/day actual): half-hour MAE ~0.13 kWh, daily MAE ~28-30%. The rule
  **over-forecasts in spring**, more with longer windows (daily bias +0.7 kWh at 1 week, +1.5 at 4, +1.8 at 8): demand
  falls as days lengthen and history reaches back into colder weeks.
- Why no ML in v0: household consumption is mostly routine; the rule captures time of day, weekday and season. ML is a v2
  experiment, kept only if it beats the rule on regret.

## 5. Solar model (physics, no ML)
`solar_kwh = kWp x (irradiance_W_m2 / 1000) x performance_ratio x 0.5 h`

- `performance_ratio` default 0.8 (config). Implemented in `engine/solar.py: solar_kwh` (slot length from config).
- Planning uses **forecast** irradiance; execution and hindsight use **actual** irradiance.
- Simplification: horizontal irradiance, no panel tilt or orientation. Document it.

## 6. Local inputs bundle (for the scenario grid)
- `python -m engine.bundle` (`make bundle`) writes `data/processed/inputs_bundle.parquet`: one row per UTC slot
  with import/export prices for the period (2025 by default) and actual + day-ahead irradiance from
  `bundle_warmup_weeks` (8) before it, enough to estimate the intraday solar error decay for any forecast window.
- Built from the same clients (cached responses reused), so a run on the bundle equals a run on the clients
  (tested). The scenario grid (`make scenarios`) reads only the bundle and the processed LCL subset, so its
  parallel runs make no network calls.
