# Build plan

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

## After v0
- [x] 12. Full-year 2025 as the default period: year runs (windows 1/2/4/8, `replan` every 2 h), monthly and seasonal views, annual README numbers.
- [x] 13. Robustness across seeds: forecast windows 1/4/8 and `replan` every 2 h on 5 fleets (`make seeds`), paired differences in the notebook. Includes the end-of-day rule cap that removed the follow_plan SoC ratchet.

## v1: demo web app
- [x] 14. API over saved runs: FastAPI service (`api/`) serving run list, summary, months, days, homes, one home-day and the cross-fleet comparison, from a results folder; tests on a tiny run.
- [x] 15. Live sandbox endpoint: visitor chooses homes, battery size, solar share and dates within limits; results cached.
- [x] 16. Next.js frontend (`web/`): headline page (year results and findings) + sandbox with the three zoom levels.
- [x] 17. Scenario grid + static export: 24 full-year scenarios (`make scenarios`), the API's answers as JSON files (`make export`), sample days; tests.
- [x] 18. Web app on static data: read `/data/*.json` instead of the API, scenario explorer in place of the sandbox (pick battery, solar share, policy; compare; sample-day half-hours).
- [x] 19. Deploy on Vercel (`*.vercel.app`, $0); README section.
- [x] 20. Swiss visual style: Hanken Grotesk + JetBrains Mono (self-hosted by `next/font`), heavy rules instead of cards, one colour per meaning (blue plan/saving, pale blue regret, ink hindsight/price, grey use, amber solar); checked at desktop and phone width, light and dark.

v1 is done (2026-12-03). The live sandbox from step 15 was removed on 2026-12-04 (step 21).

## v1 clean-up (from the code review of 2026-12-04)
Order: remove code first, then refactor without changing behaviour, then the visible site changes, deployed once.
- [x] 21. Remove the live sandbox (`api/sandbox.py`, its endpoints, models, settings, tests); the inputs bundle stays for the scenario grid (`make bundle`).
- [x] 22. Remove other dead code: the explorer export (`export_explorer_files`, `day-homes/`, `home-days/`, `full_detail`, `/days/{day}/homes`) and the unused temperature download. Old link formats and redirects stay.
- [x] 23. Merge duplicated helpers (no behaviour change): one `RUN_FILES`, shared month helpers, one slot length in hours, one run filter in `engine/results.py`.
- [x] 24. Robustness: run lookups check one folder instead of re-scanning `outputs/`; `totals_by` guards a zero potential saving.
- [x] 25. Document the rare negative daily regret in `decisions.md`.
- [x] 26. Day player: the bill so far adds up to the whole-day bill (flaw found in review).
- [x] 27. Web tidy-up: one list of month names; the UI's counts and default home come from the export (the article's prose stays written out).
- [x] 28. Export, deploy, check the live site (2026-12-04).

## Open decisions (owner: Andrea)
- [x] Simulation period: full year 2025 by default (first results were April 2025); warm-up = the forecast window before the start.
- [x] Number of homes for v0 runs: 20 by default (`--homes` for more).
- [x] Battery may export stored grid energy (pure arbitrage): yes.
- [x] Variable-length days: plan 46/50-slot clock-change days like any other day.
- [x] Re-plan frequency: every 2 h by default (`replan_every_slots = 4`). Measured (April, 20 homes): every 30 min 18.8% regret in 6.6 min; every 2 h 20.7% in 2.1 min.
- [x] v1 shape: live sandbox kept (capped), Next.js frontend, tariff choice later.
- [x] Sandbox limits: up to 31 days in 2025; 10 homes with `follow_plan`, 3 with `replan` (worst case ~15 s on a laptop).
- [x] Hosting: static site on Vercel, no API host ($0); live sandbox moved to Later, then removed (2026-12-04).
- [x] Scenario grid: battery (mixed / 5 / 9.5 / 13.5 kWh) x solar (0 / 50 / 100%) x policy, 8-week window; half-hours on 3 sample days (all days for headline and baseline).
- [x] How the exported JSON reaches Vercel: Vercel CLI from a local build (`make deploy`).
- [x] Final project name: Fleet Console.
