# Fleet Console

A simulation of a fleet of London home batteries, half of them with solar panels, running on **real electricity
prices and real weather**. Every day each battery follows a plan made the day before from forecasts; the simulation
then replays the day against what actually happened and compares the result with perfect hindsight.

The question it answers: **how much does a home battery save, and how much of the possible saving is lost to
forecast errors?**

> This is a simulation. The batteries, the fleet and the households are simulated; there is no real customer data.
> Prices and weather are real; household consumption patterns come from a public 2013 smart-meter study.

## Results (v0: April 2025, 20 homes)

![Three bills for April 2025: no battery £553, our plan £221, hindsight £129](docs/images/three_bills.png)

| April 2025, 20 homes | No battery | Our plan | Hindsight | Saving | Regret |
|---|---|---|---|---|---|
| Fleet | £552.93 | £220.61 | £128.62 | £332.32 | £91.99 (21.7%) |
| With solar (10 homes) | £42.22 | −£131.51 | −£184.24 | £173.74 | £52.72 (23%) |
| Without solar (10 homes) | £510.70 | £352.12 | £312.86 | £158.58 | £39.27 (20%) |

Energy-only bills (no standing charge). *Regret* = our plan − hindsight; the percentage is regret as a share of the
possible saving (no battery − hindsight). Solar homes have negative bills because in April their export earnings exceed
what they pay for imports.

![Regret and runtime by execution policy](docs/images/policy_comparison.png)

**Key findings**

- **The battery pays:** about £17 per home per month in April, capturing 78% of what perfect knowledge would save.
- **Forecast errors cost about a fifth of the possible saving.** The costliest days are timing misses: an evening peak
  arriving an hour earlier than forecast, right when prices are highest.
- **Longer forecast windows help**, even though they over-forecast in spring: regret falls from 25.0% (1 week of
  history) to 20.9% (8 weeks). Over-forecasting is the cheaper mistake: the battery keeps energy for the evening.
- **Re-planning only helps with new information.** Re-optimising every 30 minutes with the same forecasts changes
  almost nothing (21.5%). Feeding back the last half-hour's forecast error cuts regret to 18.8% every 30 minutes,
  or 20.7% every 2 hours (the default) in a third of the runtime.

Full analysis, day-by-day charts and a single home-day drill-down:
[`notebooks/v0_results.ipynb`](notebooks/v0_results.ipynb).

## Real vs simulated

| Real | Simulated |
|---|---|
| Octopus **Agile** import and **Agile Outgoing** export prices, half-hourly, London (region C) | The fleet: 20 homes, battery sizes (5–13.5 kWh, 2.5–5 kW), which homes have solar (3–5 kWp) |
| Weather from ECMWF via Open-Meteo: the **day-ahead forecast as issued** and the actual | Solar output from a physics formula (flat panels, performance ratio 0.8) |
| Household consumption patterns from **Low Carbon London** smart meters (2013, standard tariff) | 2013 consumption mapped onto 2025 dates by weekday and season |
| | Battery physics (90% round-trip efficiency, 10% minimum charge) and the consumption forecasts |

Every simplification and decision is logged with its reason in [`docs/decisions.md`](docs/decisions.md).

## How it works

```mermaid
flowchart LR
    F["Forecast<br/>day D-1, 16:30"] --> P["Plan<br/>optimiser, 48 half-hours"]
    P --> E["Execute<br/>against actual load and solar"]
    H["Hindsight<br/>optimiser with actuals"] --> S["Score<br/>three bills, saving, regret"]
    E --> S
    N["No battery"] --> S
```

1. **Forecast** (day D-1 at 16:30, when Octopus publishes day D's prices): prices are known exactly; consumption is
   the same-weekday average of the previous 4 weeks; solar comes from the weather forecast issued before 16:30.
2. **Plan:** a mixed-integer optimiser (PuLP + HiGHS) schedules charging and discharging for each half-hour to
   minimise the bill, within battery, export (3.68 kW) and supply limits.
3. **Execute** against actual consumption and solar. `follow_plan` runs the plan as made and lets the grid absorb
   forecast errors; `replan` re-optimises the rest of the day every 2 hours from the battery's actual level, shifting
   the remaining forecast by the latest observed error.
4. **Hindsight:** the same optimiser with perfect knowledge of the day: the best that was possible.
5. **Score:** three bills per home per day (no battery, our plan, hindsight), **saving** and **regret**.

Details: [`docs/overview.md`](docs/overview.md), [`docs/data.md`](docs/data.md), [`docs/engine.md`](docs/engine.md).

## How to run

Requirements: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 itself) and `make`. All data sources are free
and need no API keys.

```bash
make setup      # create the environment and install dependencies
make data       # download prices, weather and consumption (796 MB zip; a few minutes plus the download)
make run        # simulate April 2025 for 20 homes (~30 s); prints the three bills
make windows    # forecast windows 1, 2, 4, 8 weeks (~2 min)
make policies   # replan every 30 min / every 2 h / without correction (~15 min)
make notebook   # re-run the results notebook on the latest runs
make test       # full test suite (~450 tests), no network needed
```

`make run` accepts options, e.g. `make run ARGS="--homes 50 --policy replan --start 2025-04-01 --end 2025-04-30"`.
Each run writes parquet tables and its full configuration to `outputs/<run_id>/` (not committed).

## Limitations

- One month (April 2025) and one fleet of 20 homes; differences between settings are a few pounds per home-month and
  have not been tested across seeds or seasons yet.
- The "actual" weather is ECMWF's own analysis, not ground measurements, so solar forecast errors are probably
  understated.
- 2013 consumption mapped onto 2025: bank holidays (e.g. Easter 2025) do not line up.
- Flat panels (no tilt or orientation), no battery degradation, energy-only bills.
- Open-Meteo's free API is for non-commercial use.

## Project layout

```
engine/      the simulation: data clients (engine/data/), forecasts, optimiser, execution, scoring, CLI (engine/run.py)
tests/       pytest suite with saved API fixtures
notebooks/   v0_results.ipynb and its charts
docs/        overview, data, engine, build plan, decisions log
data/        datasets (downloaded by `make data`, not committed)
```

## Data sources and licences

- **Prices:** [Octopus Energy public API](https://developer.octopus.energy/) (Agile and Agile Outgoing).
- **Weather:** [Open-Meteo](https://open-meteo.com/) (Historical Weather and Previous Runs APIs, ECMWF IFS),
  CC BY 4.0.
- **Consumption:** "SmartMeter Energy Consumption Data in London Households", UK Power Networks' Low Carbon London
  project, published on the [London Datastore](https://data.london.gov.uk/dataset/smartmeter-energy-use-data-in-london-households),
  CC BY 4.0.
- **Code:** MIT licence (see [`LICENSE`](LICENSE)).

## What's next

- **v1:** an API around the engine and a web sandbox to pick homes, battery sizes, solar share and dates.
- **v2:** an ML consumption forecaster (kept only if it beats the simple rule on regret), richer intraday forecasts,
  a live daily mode.
