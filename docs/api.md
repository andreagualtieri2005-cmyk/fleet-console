# API (v1)

FastAPI service in `api/`: read-only endpoints over run folders written by `python -m engine.run`. Used
locally; the deployed site reads a static export of the same answers instead (see "Static export").
Start it with `make api`, then open http://localhost:8000/docs to try every endpoint.

## Settings (environment variables)
| Variable | Default | Meaning |
|---|---|---|
| `FLEET_RESULTS_DIR` | `outputs` | Folder of run folders (each: `config.json`, `summary.json`, `fleet/daily/slots.parquet`) |
| `FLEET_CORS_ORIGINS` | `http://localhost:3000` | Comma-separated browser origins allowed to call the API (the Next.js app) |

## Endpoints
| Endpoint | Returns |
|---|---|
| `GET /health` | `{"status": "ok"}` |
| `GET /runs` | Every complete run: id (folder name), label (e.g. `follow_plan, 4 wk`), policy, window, seed, homes, dates, runtime |
| `GET /runs/{id}/summary` | Period totals for the fleet, with solar and without solar: three bills, saving, regret, potential saving, regret share |
| `GET /runs/{id}/months?solar=` | The same totals per month, plus saving per home; `solar=true/false` filters homes |
| `GET /runs/{id}/days` | Fleet bills per day and the day's average import price |
| `GET /runs/{id}/homes` | Each home's battery, solar and period totals, plus the home-day with the highest regret |
| `GET /runs/{id}/homes/{home_id}/days/{YYYY-MM-DD}` | One home-day: bills, start/end SoC and every half-hour (48; 46 or 50 on clock-change days) |
| `GET /headline` | The run the web app leads with: the latest full-year, 20-home `replan every 2 h, 8 wk` run on fleet 42, and the latest `follow_plan, 4 wk` run on the same fleet as its baseline (`null` if missing); 404 if there is no such run |
| `GET /comparisons/fleets` | Full-year, 20-home setups compared with `follow_plan, 4 wk` on the same fleets: per-fleet results and paired differences (regret share and saving) |

A run id is a plain folder name directly in `FLEET_RESULTS_DIR`; anything else (a path, a dotted
name, a `.partial` or incomplete folder) is an unknown run. Unknown run, home or day → 404; malformed date → 422; a run written by an older engine (lacking the columns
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
runs in `outputs/` and the scenario grid in `outputs/scenarios/` (`make scenarios`, ~45 min on a 10-core laptop, resumable; a failed run is logged and retried on the next run).

| File | Content |
|---|---|
| `index.json` | `StaticIndex`: headline + baseline (as `GET /headline`), fleet comparison (as `GET /comparisons/fleets`), every exported run, the sample days, and the scenarios (battery, solar share, policy, period totals) |
| `runs/{id}/summary.json`, `months.json`, `days.json`, `homes.json` | As `GET /runs/{id}/summary`, `/months`, `/days`, `/homes` |
| `runs/{id}/sample-days/{date}.json` | `{home id: HomeDay}` on each sample day, every run |

- A HomeDay's `slots` are written as columns (`{field: [values]}`), ~4x smaller than repeating field names; floats keep `export_decimals` (3).
- Scenario ids name the setting: `battery-{mixed|5kwh|9.5kwh|13.5kwh}_solar-{0|50|100}_{follow_plan|replan}`.
- Sizes: ~0.4 MB per run, ~10 MB in all. Every half-hour of every run stays in its folder in `outputs/`.

## Web app (`web/`)
Next.js app over the static export: no API needed. `make web-setup` once, `make export` (or
`uv run python -m api.export --allow-partial` while the grid runs, preview only), then `make web` and open
http://localhost:3000. The page is prerendered at build time: `web/src/lib/data.ts` reads `index.json` and the
headline summary from `public/data/`, so the text, headline numbers and case table are in the HTML (the build fails
with a clear message if the export is missing). Charts and the day player fetch their own `/data/…json` files in the
browser (`web/src/api/client.ts`), which turns column tables back into the API's row shapes, so components keep the
generated types. The simulation section is prerendered with the default case and swaps to the case in the URL
(`?s=…&day=…&home=…`) once the page loads.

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
