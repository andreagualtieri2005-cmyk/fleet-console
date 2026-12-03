# API (v1)

FastAPI service in `api/`: read-only endpoints over run folders written by `python -m engine.run`, plus a
live sandbox that runs the engine on visitors' settings. Used locally; the deployed site reads a static export
of the same answers instead (see "Static export").
Start it with `make api`, then open http://localhost:8000/docs to try every endpoint.

## Settings (environment variables)
| Variable | Default | Meaning |
|---|---|---|
| `FLEET_RESULTS_DIR` | `outputs` | Folder of run folders (each: `config.json`, `summary.json`, `fleet/daily/slots.parquet`) |
| `FLEET_SANDBOX_DIR` | `outputs/sandbox` | Where sandbox runs are saved (oldest deleted beyond 200) |
| `FLEET_CORS_ORIGINS` | `http://localhost:3000` | Comma-separated browser origins allowed to call the API (the Next.js app) |

## Endpoints
| Endpoint | Returns |
|---|---|
| `GET /health` | `{"status": "ok"}` |
| `GET /runs` | Every complete run: id (folder name), label (e.g. `follow_plan, 4 wk`), policy, window, seed, homes, dates, runtime |
| `GET /runs/{id}/summary` | Period totals for the fleet, with solar and without solar: three bills, saving, regret, potential saving, regret share |
| `GET /runs/{id}/months?solar=` | The same totals per month, plus saving per home; `solar=true/false` filters homes |
| `GET /runs/{id}/days` | Fleet bills per day and the day's average import price |
| `GET /runs/{id}/days/{YYYY-MM-DD}/homes` | Every home's battery, solar and bills on one day |
| `GET /runs/{id}/homes` | Each home's battery, solar and period totals, plus the home-day with the highest regret |
| `GET /runs/{id}/homes/{home_id}/days/{YYYY-MM-DD}` | One home-day: bills, start/end SoC and every half-hour (48; 46 or 50 on clock-change days) |
| `GET /headline` | The run the web app leads with: the latest full-year, 20-home `replan every 2 h, 8 wk` run on fleet 42, and the latest `follow_plan, 4 wk` run on the same fleet as its baseline (`null` if missing); 404 if there is no such run |
| `GET /comparisons/fleets` | Full-year, 20-home setups compared with `follow_plan, 4 wk` on the same fleets: per-fleet results and paired differences (regret share and saving) |

## Live sandbox
On when `data/processed/inputs_bundle.parquet` exists (`make sandbox-data`); otherwise its endpoints answer 503.

| Endpoint | Returns |
|---|---|
| `GET /sandbox/limits` | Allowed dates, days, homes per policy, windows, battery bounds, and form defaults |
| `POST /sandbox/runs` | Body: `homes`, `start_date`, `end_date`, `battery_capacity_kwh` + `battery_power_kw` (both or neither; neither = mixed fleet), `solar_share`, `window_weeks`, `policy` (`follow_plan` / `replan`), `seed`. Answers 202 with the run id and status |
| `GET /sandbox/runs/{id}` | `queued` (with `queue_place`), `running`, `done` (with run info) or `failed` (with the error) |
| `GET /sandbox/runs/{id}/summary` … `/homes/{home_id}/days/{date}` | The same result endpoints as saved runs |

- Limits: up to 31 days inside 2025; up to 10 homes with `follow_plan`, 3 with `replan` (every 2 h). A request
  outside them gets 422 with every reason as a list of messages.
- The run id is a hash of every engine setting: the same request returns the same id and, once run, is served from
  disk. Runs queue for one worker process (queue of 10, then 503); a failed run can be submitted again.
- Typical times on a laptop: 5 homes × 1 week ~2 s; 10 homes × 31 days or 3 homes × 31 days with `replan` ~15 s.

Unknown run, home or day → 404; malformed date → 422; a run written by an older engine (lacking the columns
the period totals need) → 409 with a request to re-run it.

## Conventions
- Units in field names (`bill_plan_gbp`, `soc_kwh`, `import_price_p_per_kwh`); money is GBP, energy only.
- `start_local` is Europe/London time with its UTC offset (`Z` in winter, `+01:00` in summer).
- Period totals follow `engine.score.period_totals`; daily bills include that day's end-of-day SoC credit, so they
  do not add up to period totals.
- `regret_share` = regret / potential saving; `null` when there is no potential saving.
- Months are keyed by number (1-12): a run longer than a year would merge the same month of two years.
- Loaded runs stay in memory (a full-year run is ~12 MB of half-hourly data). Only listed folders are read, so a run
  id cannot reach paths outside the results folder.

## Static export (for the deployed site)
The deployed site has no API server: `make export` (`api/export.py`) writes the API's answers as JSON files to
`web/public/data/` (gitignored), using the same view functions and models. It needs the headline and baseline
runs in `outputs/` and the scenario grid in `outputs/scenarios/` (`make scenarios`, ~1.5 h on a 10-core laptop, resumable; a failed run is logged and retried on the next run).

| File | Content |
|---|---|
| `index.json` | `StaticIndex`: headline + baseline (as `GET /headline`), fleet comparison (as `GET /comparisons/fleets`), every exported run, which runs have every home-day's half-hours, the sample days, and the scenarios (battery, solar share, policy, period totals) |
| `runs/{id}/summary.json`, `months.json`, `days.json`, `homes.json` | As `GET /runs/{id}/summary`, `/months`, `/days`, `/homes` |
| `runs/{id}/day-homes/{YYYY-MM}.json` | `{date: every home's bills}` for one month, as columns. Only with `export_explorer_files` |
| `runs/{id}/sample-days/{date}.json` | `{home id: HomeDay}` on each sample day, every run |
| `runs/{id}/home-days/{home}/{YYYY-MM}.json` | `{date: HomeDay}` for one home and month: headline and baseline only. Only with `export_explorer_files` |

- Tables of rows are written as columns (`{field: [values]}`), a day's homes and a HomeDay's `slots`, ~4x smaller
  than repeating field names; floats keep `export_decimals` (3).
- Scenario ids name the setting: `battery-{mixed|5kwh|9.5kwh|13.5kwh}_solar-{0|50|100}_{follow_plan|replan}`.
- Sizes: ~0.4 MB per run, ~10 MB in all. `export_explorer_files` (`engine/config.py`, off since the site became
  one page) adds the explorer's files: ~37 MB per full-detail run, ~85 MB in all.

## Web app (`web/`)
Next.js app over the static export: no API needed. `make web-setup` once, `make export` (or
`uv run python -m api.export --allow-partial` while the grid runs, preview only), then `make web` and open
http://localhost:3000. Data is read from `/data/…json` (`web/src/api/client.ts`), which turns column tables back
into the API's row shapes, so components keep the generated types.

One page (`/`, `web/src/app/page.tsx`); old `/scenarios` and `/explore` links redirect to it (`web/next.config.ts`).

The page reads as a short article: plain section headings (`Section` in `ui.tsx`) and running text (`Prose`)
that introduces each chart in a sentence, with no numbered chapters, sub-titles or bold lead-ins.

| Section | Shows |
|---|---|
| Title and summary, The problem, The data, The approach (`Paper.tsx`) | The question, the data sources, the daily loop (forecast, plan, run, hindsight, score) as five small boxes, and the forecasts, optimiser and three bills in prose. Figures in the text come from the headline run |
| What happened in 2025 (`Headline.tsx`) | Always the headline run: the three bills for the 20 homes, their running totals day by day, and what one home saved each month (the best month named in the text) |
| Watch a battery work (`Scenarios.tsx`, `DayPlayer.tsx`), `?s={id}&day=…&home=…` | The case buttons (battery, solar, planning); a sample day half-hour by half-hour for one home (picked with a toggle), its battery and a solar / grid / home / battery flow diagram beside the price, battery and use charts, drawn up to the clock; a heatmap of every case's full-year saving for the 20 homes, the chosen one outlined (cases change only through the buttons) |
| What the simulation leaves out and what could be improved (`Paper.tsx`) | Price-taker homes, the simplified battery, one weather location, 2013 households, simple forecasts; then the next steps (better forecasts, a hedging planner, a more honest battery, price response at scale) |

No "Show as table" folds: every chart's key numbers are in text next to it.

Types: `web/src/api/schema.ts` is generated from the API's OpenAPI schema plus the export's `StaticIndex` and
`ScenarioRun` (`api/openapi.py`); after changing `api/models.py`, run `make web-types` and commit both files
(`web/openapi.json` too).
