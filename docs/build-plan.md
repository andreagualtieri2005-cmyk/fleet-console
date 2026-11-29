# Build plan (v0)

One step per session. Each step ends with working code, tests where relevant, an update to `decisions.md`, a commit and a push.
Mark steps done here as we go.

- [x] 1. Repo hygiene: `.gitignore` (Python + `data/` + `outputs/` + `.env*`), `pyproject.toml` (Python 3.12, uv), Makefile (setup / data / run / test / lint), ruff, pytest, `decisions.md`, `data/README.md`.
- [x] 2. Octopus client: import + export, product discovery, multi-product date ranges, caching + tests.
- [x] 3. Low Carbon London loader: subset, clean, parquet; date-mapping function + tests.
- [x] 4. Open-Meteo client (actual via Historical Weather API + day-ahead forecast via Previous Runs API) + solar model + tests.
- [x] 5. Optimiser (any horizon, starting SoC) + sanity tests.
- [x] 6. Forecast rule + warm-up handling + tests.
- [x] 7. Execution (`follow_plan`), hindsight, no-battery bill, scoring + tests.
- [x] 8. Fleet generator + CLI run over a date range.
- [x] 9. Results notebook: three zoom levels + forecast-window comparison.
- [x] 10. `replan` execution policy + runtime measurement + `follow_plan` vs `replan` comparison.
- [x] 11. README for v0: what it does, what's real vs simulated, how to run, first results.

## Open decisions (owner: Andrea)
- [x] Simulation period for the first results: 1-30 Apr 2025; warm-up = the forecast window before it (4-31 Mar for 4 weeks); full year 2025 later.
- [x] Number of homes for v0 runs: 20 by default (`--homes` for more).
- [x] Battery may export stored grid energy (pure arbitrage): yes.
- [x] Variable-length days: plan 46/50-slot clock-change days like any other day.
- [x] Re-plan frequency: every 2 h by default (`replan_every_slots = 4`). Measured (April, 20 homes): every 30 min 18.8% regret in 6.6 min; every 2 h 20.7% in 2.1 min.
- [ ] Final project name.
