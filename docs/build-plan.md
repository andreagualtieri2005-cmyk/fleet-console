# Build plan (v0)

One step per session. Each step ends with working code, tests where relevant, an update to `decisions.md`, a commit and a push.
Mark steps done here as we go.

- [x] 1. Repo hygiene: `.gitignore` (Python + `data/` + `outputs/` + `.env*`), `pyproject.toml` (Python 3.12, uv), Makefile (setup / data / run / test / lint), ruff, pytest, `decisions.md`, `data/README.md`.
- [x] 2. Octopus client: import + export, product discovery, multi-product date ranges, caching + tests.
- [ ] 3. Low Carbon London loader: subset, clean, parquet; date-mapping function + tests.
- [ ] 4. Open-Meteo client (actual via Historical Weather API + day-ahead forecast via Previous Runs API) + solar model + tests.
- [ ] 5. Optimiser (any horizon, starting SoC) + sanity tests.
- [ ] 6. Forecast rule + warm-up handling + tests.
- [ ] 7. Execution (`follow_plan`), hindsight, no-battery bill, scoring + tests.
- [ ] 8. Fleet generator + CLI run over a date range.
- [ ] 9. Results notebook: three zoom levels + forecast-window comparison.
- [ ] 10. `replan` execution policy + runtime measurement + `follow_plan` vs `replan` comparison.
- [ ] 11. README for v0: what it does, what's real vs simulated, how to run, first results.

## Open decisions (owner: Andrea)
- [x] Simulation period for the first results: 1-30 Apr 2025, warm-up 3-31 Mar 2025; full year 2025 later.
- [ ] Number of homes for v0 runs (suggested 20). Needed before step 8.
- [ ] Whether the battery may export stored grid energy (pure arbitrage) or only solar/stored solar. Needed before step 5.
- [ ] Variable-length days: should the engine plan 46/50-slot clock-change days, or should periods avoid them? Needed before step 5.
- [ ] Re-plan frequency (every 30 min vs every 2 h), after measuring runtime in step 10.
- [ ] Final project name.
