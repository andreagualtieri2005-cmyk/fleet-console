# CLAUDE.md: Fleet Console

## What this is
A simulation of a fleet of UK home batteries (some homes with solar) on **real** prices and weather.
Each day: forecast → plan (optimiser, 48 half-hours) → execute against actual data → hindsight → score.
Core output per home per day: **three bills** (no battery / our plan / perfect hindsight), saving and regret.
Full overview: `docs/overview.md`.

## Scope
**v0 and v1 are done** (engine + CLI + notebook; FastAPI service over the engine + Next.js demo with headline results
and a scenario explorer, deployed as a static site; no live sandbox). v2 is a list of options (`docs/overview.md`):
build none of them, and no ML or tariff choice, unless I explicitly ask. If something
belongs to v2 or later, note it under "Later" in `docs/decisions.md` instead of building it.

## Read before working on a module
| Working on | Read first |
|---|---|
| Data clients, consumption mapping, forecast rule, solar | `docs/data.md` |
| Optimiser, execution policies, scoring, tests | `docs/engine.md` |
| API service, web app | `docs/api.md` |
| What to build next, open decisions | `docs/build-plan.md` |

Read only what the current step needs.

## Working agreement
- **Plan before building:** at the start of each step, propose the plan in a few bullets and wait for my OK.
- Items marked **[OPEN]** in the docs are my decisions: ask, don't decide.
- **Explain choices** in one line; real decisions go in `docs/decisions.md` (one line + reason).
- **No new dependency** without saying why.
- If a doc is wrong or outdated, tell me and propose the fix; don't silently diverge from it.

## Conventions
- Python 3.12, `uv`, `ruff`, `pytest`. Type hints and docstrings on public functions. Short modules.
- **Units in names:** `price_p_per_kwh`, `energy_kwh`, `power_kw`, `bill_gbp`. Timestamps UTC internally, shown in Europe/London.
- **No magic numbers:** parameters live in `engine/config.py`.
- **Tests** for all pure logic. No live API calls in tests (use saved fixtures).
- Engine = pure functions with config passed in (it will later sit behind an API).
- **Honesty:** never imply real customer data; every simplification goes in `docs/decisions.md`.

## Git
- Small, changelog-style commits ("Add Octopus export price client"). Commit and push at the end of each step.
- Never commit data files (`data/`, `outputs/`) or secrets (`.env*`).

## Repo layout
```
engine/         config.py, clock, data/ (octopus, weather, lcl, lcl_clean, date_mapping), consumption (load + its forecast),
                solar, battery, fleet, inputs, bundle, optimise, execute, intraday, simulate, score, results,
                scenarios, run (CLI)
api/            FastAPI service over the engine (v1)
web/            Next.js demo (v1)
tests/
notebooks/      v0_results.ipynb
docs/           overview, data, engine, build-plan, decisions
data/           README.md only in git (datasets gitignored)
```
