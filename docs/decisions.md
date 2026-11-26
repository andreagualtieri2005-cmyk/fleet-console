# Decisions log

One line per decision: what was decided, and why. Newest at the bottom.

## Design
- 2026-11-26: Battery dispatch is automated by an optimiser; humans are not in the dispatch loop. Why: this is how real fleets and smart tariffs work.
- 2026-11-26: No LLM in the product. Why: public demo with no running API costs; the "AI" is the planning/optimisation engine.
- 2026-11-26: Consumption forecast = 4-week same-weekday average, no ML in v0. Why: household load is mostly routine; ML must first beat this baseline on regret (v2).
- 2026-11-26: Solar from a physics formula on irradiance, no ML. Why: no solar output data in Low Carbon London; physics is enough for v0.
- 2026-11-26: Score with three bills (no battery / plan / hindsight) and regret. Why: shows both the value of the battery and the cost of forecast errors, in £.
- 2026-11-26: Execution is pluggable: `follow_plan` first, then `replan` (intraday MPC). Why: re-planning is how real systems handle forecast errors; comparing the two is a key result.
- 2026-11-26: Real prices (Octopus Agile), real weather (Open-Meteo), real consumption patterns (Low Carbon London 2013, mapped onto recent dates). Why: no public dataset has all three for the same period.

## Tooling
- 2026-11-26: uv for envs and the lockfile, ruff for lint and format, pytest for tests, hatchling as build backend. Why: fast, standard, and only one config file (`pyproject.toml`).
- 2026-11-26: No runtime dependencies until a step needs one; each is added with a reason. Why: keeps the engine lean and every dependency justified.

## Later (not in v0)
- FastAPI + Next.js sandbox (v1)
- LightGBM forecaster, intraday forecast updates, live daily mode, ops console with fault injection, battery wear cost (v2)
