# API (v1)

FastAPI service in `api/`, read-only, over run folders written by `python -m engine.run`.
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
| `GET /comparisons/fleets` | Full-year, 20-home setups compared with `follow_plan, 4 wk` on the same fleets: per-fleet results and paired differences (regret share and saving) |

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
