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
- If the download can't be automated, document the manual step in `data/README.md`.
- Check and record the dataset licence in `decisions.md`.

### Mapping 2013 consumption onto simulation dates
For each simulation date `d`, use the 2013 date with the **same weekday** and the **closest day of year** to `d`.
Known limitation: bank holidays won't align. Document it.

## 3. Weather and irradiance: Open-Meteo
- **Actual** weather: Historical Weather API (`archive-api.open-meteo.com`).
- **Day-ahead forecast:** Previous Runs API (`previous-runs-api.open-meteo.com/v1/forecast`), variable
  `shortwave_radiation_previous_day1` = the forecast made ~24 h before each hour. Available from January 2024.
  Verified 2026-11-26: present for London with no gaps over 3 Mar - 30 Apr 2025.
  Not the Historical Forecast API: that one stitches together very short-range forecasts, so it is far more accurate than
  anything known the day before.
  - The offset is per hour, so for hours after the plan time (`plan_time_local`, default 16:30 on D-1) `day1` would
    come from a run issued *after* the plan. For those hours use `shortwave_radiation_previous_day2` instead
    (`engine/data/weather.py: select_day_ahead`). Fetch both leads.
  - Fallback `forecast = actual + realistic noise` only if a future period lacks data, and only after asking.
- Variables: `shortwave_radiation` (W/m²), `temperature_2m`. Location: central London (single location in v0).
- Hourly data → interpolate to half-hourly.

## 4. Consumption forecast rule (v0)
> Forecast for half-hour `h` on day `D` = average consumption at half-hour `h` on the same weekday over the previous 4 weeks.

- Parameter `forecast_window_weeks` (default 4). Compare 1, 2, 4 and 8 by regret.
- **Warm-up:** the simulation loads the 4 weeks before the start date as history; results are reported from the start date only.
  First period: warm-up 3-31 Mar 2025, results 1-30 Apr 2025 (see `decisions.md`).
- Implement behind a simple interface, `forecast(home, day) -> 48 values`, so other rules and (in v2) ML models can be swapped in.
- Why no ML in v0: household consumption is mostly routine; the rule captures time of day, weekday and season. ML is a v2
  experiment, kept only if it beats the rule on regret.

## 5. Solar model (physics, no ML)
`solar_kwh = kWp x (irradiance_W_m2 / 1000) x performance_ratio x 0.5 h`

- `performance_ratio` default 0.8 (config).
- Planning uses **forecast** irradiance; execution and hindsight use **actual** irradiance.
- Simplification: horizontal irradiance, no panel tilt or orientation. Document it.
