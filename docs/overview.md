# Overview

## What we are building
A simulation of a fleet of UK home batteries (some homes with solar panels) running on
**real electricity prices and real weather**. Every day, each battery follows a plan made the
day before from forecasts, and we measure how good that plan was.

## The daily loop (per home, per day D)

```
1. FORECAST   (as of day D-1, ~16:30, when Octopus publishes day D prices)
   - prices for D: known exactly (real Agile import + export prices)
   - consumption for D: forecast with a simple rule (see data.md)
   - solar for D: forecast irradiance x panel size (see data.md)
2. PLAN       optimiser -> 48 half-hour decisions (charge / discharge / import / export)
3. EXECUTE    the plan runs against ACTUAL consumption and ACTUAL solar -> actual bill
4. HINDSIGHT  re-run the optimiser with actual consumption and solar (perfect knowledge)
5. SCORE      three bills per home per day, plus regret
```

## How energy flows in a home
The battery sits **alongside** the grid, not between grid and house. At every moment the house's demand is met by
solar first, then the battery (if discharging), and the grid automatically covers the rest. The house never lacks power.
The optimiser only decides how much the battery charges or discharges in each slot; grid import and export follow from
the energy balance:

`solar + grid_import + discharge = consumption + charge + grid_export`

## The three bills (the core output)

| Bill | Meaning |
|---|---|
| `bill_no_battery_gbp` | Same home, same solar, no battery |
| `bill_plan_gbp` | Battery following our forecast-based plan (under the chosen execution policy) |
| `bill_hindsight_gbp` | Battery with perfect knowledge of the day (best possible) |

- `saving_gbp = bill_no_battery - bill_plan`: what the battery earned
- `regret_gbp = bill_plan - bill_hindsight`: what forecast errors cost

Regret is a **scorecard**, not a feedback loop. It is used to compare forecast rules and execution policies, and to judge
whether better forecasting is worth building. In v0 nothing adjusts itself automatically.

## What is real and what is simulated
- **Real:** electricity prices (Octopus Agile), weather and irradiance (Open-Meteo), household consumption patterns (Low Carbon London smart meters).
- **Simulated:** the fleet itself (which home has which battery and panels), the batteries' behaviour, and the mapping of 2011-2014 consumption onto recent dates.

## Roadmap
- **v0 (done):** Python engine + CLI + results notebook. A handful of homes, any date range. Baseline execution first, then intraday re-planning.
- **v1 (done):** FastAPI service wrapping the engine (local) + Next.js demo, deployed as a static site on Vercel ($0, no server): the API's answers are exported as JSON. One page: the full-year results (three bills, running totals, month by month), then a simulation of a sample day for a chosen case (battery size x solar share x planning policy, 24 in all) with a table of every case's full-year saving. A live sandbox (visitors' own settings) was built in step 15 but is not planned for the site; its code runs locally only. Agile only: tariff choice comes later.
- **v2 (options, nothing started):** close the gap to hindsight and make the model more honest. Full list under "Later" in `decisions.md`.
  - *Measure first:* split regret between the load and solar forecasts by giving the planner one of them perfectly.
  - *Load forecast:* remove the seasonal bias (trend-scaled profile or exponential smoothing); a LightGBM model pooled over homes (time of day, weekday, lags, temperature from 2013 to match the households, day length, holidays); a deliberately high quantile forecast, since over-forecasting is the cheaper error. ARIMA-style models only for the intraday error correction (beyond AR(1)), not day-ahead. Every forecaster is kept only if it beats the rule on regret.
  - *Solar forecast:* bias-correct ECMWF irradiance by hour and season; fresher forecast runs at each re-plan.
  - *Optimiser:* plan across forecast scenarios instead of one point forecast; value end-of-day energy at tomorrow's prices (and plan into tomorrow once its prices are out); re-plan every 30 min, made affordable by LP without binaries on days without negative prices and warm starts.
  - *Battery and market:* charge taper near full, self-discharge, wear cost; fleet-scale price response.
  - *Method:* choose settings on 2024 (or months before the test month) and report 2025 untouched; compare on the 5 fleets.
  - Also: live daily mode via GitHub Actions; ops console with fault injection and exception detection.
