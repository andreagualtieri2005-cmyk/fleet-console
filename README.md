# Fleet Console

A simulation of a fleet of London home batteries, half of them with solar panels, running on **real electricity
prices and real weather**. Every day each battery follows a plan made the day before from forecasts; the simulation
then replays the day against what actually happened and compares the result with perfect hindsight.

The question it answers: **how much does a home battery save, and how much of the possible saving is lost to
forecast errors?**

> This is a simulation. The batteries, the fleet and the households are simulated; there is no real customer data.
> Prices and weather are real; household consumption patterns come from a public 2013 smart-meter study.

Live demo: https://fleet-console-livid.vercel.app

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
5. **Score:** three bills per home per day (no battery, my plan, hindsight), **saving** and **regret**.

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
make seeds      # the key comparisons on 5 fleets, 6 runs in parallel (~1.5 h)
make notebook   # re-run the results notebook on the latest runs
make api        # local only: saved runs at http://localhost:8000 (the site doesn't use it)
make web-setup  # install the web app's packages (Node 20+), once
make bundle     # 2025 prices and weather in one local file, for the scenario grid (seconds, once)
make scenarios  # the scenario grid: 24 full-year runs, 6 at a time (~45 min, resumable)
make export     # the runs as static JSON for the web app (web/public/data, ~10 MB)
make web        # the web app at http://localhost:3000, reading the static export
make test       # full test suite (~490 tests), no network needed
```

`make run` accepts options, e.g. `make run ARGS="--start 2025-04-01 --end 2025-04-30"` for one month (~25 s) or
`--homes 50 --policy replan`.
Each run writes parquet tables and its full configuration to `outputs/<run_id>/` (not committed).

### Deploy

The site is static, hosted on Vercel's free plan with no server.
The exported JSON is not in git, so the site is built and uploaded from a laptop rather than from GitHub
(the Vercel project has no git connection):

```bash
cd web && npx vercel login && npx vercel link   # once
make deploy     # build locally and upload to production, data included
```

## Limitations

- Fleets of 20 homes; the main results are one fleet (seed 42), the comparisons were repeated on 5. Differences
  between settings are small (fractions of a point to 3 points of regret).
- The "actual" weather is ECMWF's own analysis, not ground measurements, so solar forecast errors are probably
  understated.
- 2013 consumption mapped onto 2025: bank holidays and school holidays do not line up.
- Flat panels (no tilt or orientation), no battery degradation, energy-only bills.
- Open-Meteo's free API is for non-commercial use.

## Project layout

```
engine/      the simulation: data clients (engine/data/), forecasts, optimiser, execution, scoring, CLI (engine/run.py)
tests/       pytest suite with saved API fixtures
api/         FastAPI service over saved runs (local) and the static JSON export for the site
web/         Next.js demo, deployed as a static site on Vercel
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
