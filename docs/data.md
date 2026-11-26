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
- **Forecast as issued at the time:** Historical Forecast API. Verify the date range it covers. If forecasts are unavailable
  for the chosen period, fall back to `forecast = actual + realistic noise` and record the decision.
- Variables: `shortwave_radiation` (W/m²), `temperature_2m`. Location: central London (single location in v0).
- Hourly data → interpolate to half-hourly.

## 4. Consumption forecast rule (v0)
> Forecast for half-hour `h` on day `D` = average consumption at half-hour `h` on the same weekday over the previous 4 weeks.

- Parameter `forecast_window_weeks` (default 4). Compare 1, 2, 4 and 8 by regret.
- **Warm-up:** the simulation loads the 4 weeks before the start date as history; results are reported from the start date only.
- Implement behind a simple interface, `forecast(home, day) -> 48 values`, so other rules and (in v2) ML models can be swapped in.
- Why no ML in v0: household consumption is mostly routine; the rule captures time of day, weekday and season. ML is a v2
  experiment, kept only if it beats the rule on regret.

## 5. Solar model (physics, no ML)
`solar_kwh = kWp x (irradiance_W_m2 / 1000) x performance_ratio x 0.5 h`

- `performance_ratio` default 0.8 (config).
- Planning uses **forecast** irradiance; execution and hindsight use **actual** irradiance.
- Simplification: horizontal irradiance, no panel tilt or orientation. Document it.
