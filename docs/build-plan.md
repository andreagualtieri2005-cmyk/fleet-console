# Build plan (v0)

One step per session. Each step ends with working code, tests where relevant, an update to `decisions.md`, a commit and a push.
Mark steps done here as we go.

- [x] 1. Repo hygiene: `.gitignore` (Python + `data/` + `outputs/` + `.env*`), `pyproject.toml` (Python 3.12, uv), Makefile (setup / data / run / test / lint), ruff, pytest, `decisions.md`, `data/README.md`.
- [x] 2. Octopus client: import + export, product discovery, multi-product date ranges, caching + tests.
- [x] 3. Low Carbon London loader: subset, clean, parquet; date-mapping function + tests.
- [x] 4. Open-Meteo client (actual via Historical Weather API + day-ahead forecast via Previous Runs API) + solar model + tests.
- [x] 5. Optimiser (any horizon, starting SoC) + sanity tests.
- [x] 6. Forecast rule + warm-up handling + tests.
- [ ] 7. Execution (`follow_plan`), hindsight, no-battery bill, scoring + tests.
- [ ] 8. Fleet generator + CLI run over a date range.
- [ ] 9. Results notebook: three zoom levels + forecast-window comparison.
- [ ] 10. `replan` execution policy + runtime measurement + `follow_plan` vs `replan` comparison.
- [ ] 11. README for v0: what it does, what's real vs simulated, how to run, first results.

## Open decisions (owner: Andrea)
- [x] Simulation period for the first results: 1-30 Apr 2025; warm-up = the forecast window before it (4-31 Mar for 4 weeks); full year 2025 later.
- [ ] Number of homes for v0 runs (suggested 20). Needed before step 8.
- [x] Battery may export stored grid energy (pure arbitrage): yes.
- [x] Variable-length days: plan 46/50-slot clock-change days like any other day.
- [ ] Re-plan frequency (every 30 min vs every 2 h), after measuring runtime in step 10.
- [ ] Final project name.
