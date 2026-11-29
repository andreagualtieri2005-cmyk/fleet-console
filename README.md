# Fleet Console

A simulation of a fleet of London home batteries, half of them with solar panels, running on **real electricity
prices and real weather**. Every day each battery follows a plan made the day before from forecasts; the simulation
then replays the day against what actually happened and compares the result with perfect hindsight.

The question it answers: **how much does a home battery save, and how much of the possible saving is lost to
forecast errors?**

> This is a simulation. The batteries, the fleet and the households are simulated; there is no real customer data.
> Prices and weather are real; household consumption patterns come from a public 2013 smart-meter study.

## Results (v0: full year 2025, 20 homes)

![Three bills for 2025: no battery £9,908, our plan £5,459, hindsight £4,367](docs/images/three_bills.png)

| 2025, 20 homes | No battery | Our plan | Hindsight | Saving | Regret |
|---|---|---|---|---|---|
| Fleet | £9,908 | £5,459 | £4,367 | £4,449 | £1,092 (19.7%) |
| With solar (10 homes) | £3,198 | £969 | £345 | £2,229 | £624 (22%) |
| Without solar (10 homes) | £6,711 | £4,490 | £4,022 | £2,220 | £468 (17%) |

Energy-only bills (no standing charge). *Regret* = our plan − hindsight; the percentage is regret as a share of the
possible saving (no battery − hindsight).

![Regret and runtime by execution policy](docs/images/policy_comparison.png)

**Key findings**

- **The battery pays all year:** about £18.50 per home per month, capturing 80% of what perfect knowledge would save.
  It saves most in January (£28 per home: big winter loads, wide price spreads) and in September–October (£24–25).
- **Forecast errors cost about a fifth of the possible saving.** In pounds, regret follows consumption (£7.60 per home
  in January, £3.30 in September). As a share it is highest in February (33%), July and December (26%), when price
  spreads are narrow and there is less saving to lose it from. The costliest days are misses around the evening
  peak (more load, or load at a different time, than forecast), right when prices are highest.
- **Longer forecast windows help in every season:** regret falls from 22.6% (1 week of history) to 19.2% (8 weeks),
  even though long windows lag the seasons (over-forecasting in spring, under-forecasting in autumn).
- **Re-planning helps only with new information, and only a little:** re-optimising every 2 hours with the latest
  forecast error fed back lowers regret to 18.5% (+£125 for the fleet over the year) at about 4× the runtime.
  In April, every 30 minutes reached 18.8% vs 21.7%; re-planning without the error feedback changed almost nothing.

The first results were for April 2025 alone (saving £332, regret 21.7%); they are kept in
[`docs/engine.md`](docs/engine.md).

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
make run        # simulate 2025 for 20 homes (~8 min); prints the three bills
make windows    # forecast windows 1, 2, 4, 8 weeks (~30 min)
make policies   # replan every 2 h (~30 min); make policies-full adds every 30 min and no correction
make notebook   # re-run the results notebook on the latest runs
make test       # full test suite (~450 tests), no network needed
```

`make run` accepts options, e.g. `make run ARGS="--start 2025-04-01 --end 2025-04-30"` for one month (~25 s) or
`--homes 50 --policy replan`.
Each run writes parquet tables and its full configuration to `outputs/<run_id>/` (not committed).

## Limitations

- One fleet of 20 homes (seed 42); differences between settings are a few pounds per home per month and have not been
  tested across fleets yet.
- Under `follow_plan` a few homes' overnight charge level creeps up over the year when the export limit cuts a
  planned discharge (logged in `docs/decisions.md`; regret is unaffected).
- The "actual" weather is ECMWF's own analysis, not ground measurements, so solar forecast errors are probably
  understated.
- 2013 consumption mapped onto 2025: bank holidays and school holidays do not line up.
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
