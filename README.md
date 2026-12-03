# Fleet Console

A simulation of a fleet of London home batteries, half of them with solar panels, running on **real electricity
prices and real weather**. Every day each battery follows a plan made the day before from forecasts; the simulation
then replays the day against what actually happened and compares the result with perfect hindsight.

The question it answers: **how much does a home battery save, and how much of the possible saving is lost to
forecast errors?**

> This is a simulation. The batteries, the fleet and the households are simulated; there is no real customer data.
> Prices and weather are real; household consumption patterns come from a public 2013 smart-meter study.

## The demo (v1)

**https://fleet-console-livid.vercel.app**: one page, read like a short paper. The problem, the data and the
approach (including how the optimiser works), then the year's results for 20 homes (the three bills, how they add
up through 2025, and month by month), a simulation where you pick a battery, solar and planning case and watch a
sample day play out for one home, and the limitations.

The site's headline is the best setup found in v0 (re-plan every 2 hours, 8-week forecast window), so its numbers
are a little better than the v0 table below: £4,612 saved for 20 homes in 2025 (£19.23 per home per month),
capturing 82% of what perfect hindsight would save.

**Scenario grid** (same 20 homes, full year 2025, 8-week window): saving per home per month, each cell is
"plan once a day → re-plan every 2 hours".

| Battery | No solar | Solar on half the homes | Solar on every home |
|---|---|---|---|
| Mixed (5–13.5 kWh) | £18.24 → £18.57 | £18.91 → **£19.23** | £19.73 → £20.01 |
| 5 kWh | £13.19 → £13.42 | £13.58 → £13.77 | £13.96 → £14.10 |
| 9.5 kWh | £18.91 → £19.20 | £19.68 → £19.97 | £20.47 → £20.73 |
| 13.5 kWh | £23.20 → £23.66 | £24.03 → £24.54 | £24.91 → £25.42 |

- Re-planning beats planning once a day in all 12 pairs (0.7 to 1.3 points less of the possible saving missed).
- A bigger battery saves more and misses a smaller share: about 21% missed with 5 kWh, about 15% with 13.5 kWh.
- More solar adds saving, but slightly more of it is missed.

The bold cell is the headline setup and reproduces the headline run (£4,612, to within £0.003).

## Results (v0: full year 2025, 20 homes)

![Three bills for 2025: no battery £9,908, my plan £5,399, hindsight £4,313](docs/images/three_bills.png)

| 2025, 20 homes | No battery | My plan | Hindsight | Saving | Regret |
|---|---|---|---|---|---|
| Fleet | £9,908 | £5,399 | £4,313 | £4,509 | £1,086 (19.4%) |
| With solar (10 homes) | £3,198 | £942 | £321 | £2,255 | £621 (22%) |
| Without solar (10 homes) | £6,710 | £4,457 | £3,992 | £2,254 | £465 (17%) |

Energy-only bills (no standing charge). *Regret* = my plan − hindsight; the percentage is regret as a share of the
possible saving (no battery − hindsight). Over a period, charge left in the battery at the end counts at that
day's average import price, once.

![Regret and runtime by execution policy](docs/images/policy_comparison.png)

**Key findings** (checked on 5 different fleets of 20 homes: the direction of every comparison below holds in all 5)

- **The battery pays all year:** about £19 per home per month (£18–19 across the 5 fleets), capturing about 80% of
  what perfect knowledge would save. It saves most in January (£28 per home: big winter loads, wide price spreads)
  and in September–October (£24–25).
- **Forecast errors cost about a fifth of the possible saving** (18–20% across fleets). In pounds, regret follows
  consumption (£7.60 per home in January, £3.30 in September). As a share it is highest in February (33%), July (25%) and
  December (26%), when price spreads are narrow and there is less saving to lose it from. The costliest days are
  misses around the evening peak (more load, or load at a different time, than forecast), right when prices are
  highest.
- **Use at least 4 weeks of history for the consumption forecast.** One week costs 2.7 points more regret than four
  (2.2 to 3.0 across fleets). Eight weeks is slightly better than four in every fleet, but only by 0.3 points
  (0.0 to 0.5), even though long windows lag the seasons (over-forecasting in spring, under-forecasting in autumn).
- **Re-planning every 2 hours is a small, consistent gain:** 0.7 points less regret (0.4 to 1.0 across fleets),
  but only £1.50–3.30 more saving per home per year, at about 4× the runtime of the simulation (a real battery would need a fraction of a
  second per day). Its new information is only the latest forecast error; re-planning without it changed almost
  nothing in April.
- **The best setup combines both:** re-planning every 2 hours on the 8-week window cuts regret by 1.1 points
  (0.8 to 1.6, better in every fleet; 17.7% on average), slightly more than the two gains added up. The window
  improves the day-ahead shape, re-planning reacts to the day's surprises.

The first results were for April 2025 alone (saving £337, regret 21.3%); they are kept in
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
make sandbox-data  # 2025 prices and weather in one local file, for the local sandbox (seconds, once)
make api        # local only: saved runs and the sandbox at http://localhost:8000 (the site doesn't use it)
make web-setup  # install the web app's packages (Node 20+), once
make scenarios  # the scenario grid: 24 full-year runs, 6 at a time (~45 min, resumable)
make export     # the runs as static JSON for the web app (web/public/data, ~10 MB)
make web        # the web app at http://localhost:3000, reading the static export
make test       # full test suite (~490 tests), no network needed
```

`make run` accepts options, e.g. `make run ARGS="--start 2025-04-01 --end 2025-04-30"` for one month (~25 s) or
`--homes 50 --policy replan`.
Each run writes parquet tables and its full configuration to `outputs/<run_id>/` (not committed).

### Deploy

Live at **https://fleet-console-livid.vercel.app**: a static site on Vercel's free plan, with no server.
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

## What's next

- **v1 (done):** an API around the engine, a static export, and the [demo site](https://fleet-console-livid.vercel.app).
- **v2 (options):** find out whether the load or the solar forecast causes more regret; better forecasts (remove the
  seasonal bias, an ML model pooled over homes, forecasts judged by regret); a planner that hedges across possible
  days and values the energy left at night; re-planning every half-hour; a more realistic battery (charge taper,
  self-discharge, wear); prices that respond to many batteries. Settings chosen on 2024, results reported on 2025.
- **Later:** tariff choice.
