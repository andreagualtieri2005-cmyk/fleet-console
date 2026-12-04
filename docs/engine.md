# Engine: fleet, optimiser, execution, scoring

## 1. Fleet generation
A seeded generator creates N homes. Each home has:
- one Low Carbon London household (random, from the processed subset)
- a battery: capacity and power drawn from configurable ranges (default 5-13.5 kWh, 2.5-5 kW)
- solar with probability `solar_share` (default 0.5): kWp drawn from a range (default 3-5 kWp)

Same seed = same fleet, so results are reproducible.
- Implemented in `engine/fleet.py`. Sizes are drawn uniformly from the ranges and rounded to 0.1 (like product specs);
  default fleet: 20 homes, seed 42.

## 2. Optimiser
Use **PuLP** for a readable formulation with the **HiGHS** solver (fast; needed for re-planning).
The optimiser accepts **any horizon length and a starting SoC**, so the same function serves day-ahead planning,
intraday re-planning and hindsight.

**Inputs:** import price, export price, load forecast, solar forecast (one value per slot); battery parameters; starting state of charge (SoC).

**Variables per slot:** charge, discharge, SoC, grid import, grid export, curtailed solar (all kWh).

**Constraints:**
- Energy balance: `solar - curtailed + import + discharge = load + charge + export` (curtailment keeps the problem
  feasible when solar exceeds load + charging + export limit, and lets the plan switch solar off when importing pays)
- SoC continuity: `soc[t] = soc[t-1] + charge * eta_c - discharge / eta_d`
- `soc_min <= soc <= capacity` (soc_min e.g. 10% of capacity)
- charge, discharge per slot <= `power_kw x 0.5`
- export per slot <= export limit (default 3.68 kW x 0.5 h, typical UK domestic limit)
- **End-of-day rule:** `soc[end of day] >= min(soc[start of day], soc_start_share x capacity)`, so the optimiser can't
  "win" by emptying the battery at midnight, yet may sell energy left above the reference level (50%) by an earlier
  day (`Battery.end_soc_floor_kwh`). Applies to plan, re-plans and hindsight.
- **Grid direction:** if import price can drop below export price (e.g. negative prices), the LP may import and export in the same slot. Prevent this with a binary variable (MILP) and add a test case.
- **Battery direction:** a second binary prevents charging and discharging in the same slot (with negative prices the LP
  would otherwise do it to waste energy for profit). Verified: relaxing both binaries produces simultaneous flows.
- Import per slot <= `import_limit_kw x 0.5` (23 kW, a 100 A supply); also the big-M for the grid binary.
- The battery may export energy it charged from the grid (arbitrage), as Agile Outgoing allows.
- Implemented in `engine/optimise.py: optimise(...)`; infeasible inputs raise `ValueError`. Median solve 17 ms for 48
  slots. Clock-change days (46/50 slots) need nothing special.

**Objective:** minimise `sum(import x import_price - export x export_price)`.
Optional `wear_cost_p_per_kwh` (default 0) per kWh discharged, for v2.

**Battery defaults (config):** round-trip efficiency 90% (`eta_c = eta_d = sqrt(0.9)`), soc_min 10%, starting SoC on the first day 50%.

## 3. Execution (the plan meets reality)
Execution is pluggable via `execution_policy` in config. Design `execute.py` around a policy interface from the start.

**`follow_plan` (build first, the baseline)**
- The battery follows the planned charge/discharge per slot, clipped so SoC stays within limits.
- Planned solar curtailment is followed too (capped at actual solar): at negative import prices the plan switches panels
  off to import more, and that is a real control action.
- Mismatch between planned and actual load or solar is absorbed by the grid (extra import or export), respecting the export limit.
- If actual surplus exceeds the export limit: first reduce battery discharge (energy stays stored), then curtail solar.
  If import would exceed the import limit: reduce charging; load alone above it raises an error.
- Implemented in `engine/execute.py` (`POLICIES`, chosen by `execution_policy`); the daily loop is
  `engine/simulate.py: simulate_day`, scoring in `engine/score.py`.

**`replan` (build right after the baseline works)**
Model predictive control (rolling horizon) within the day:
- At each re-plan point, run the same optimiser for the **remaining slots** of the day, starting from the battery's **actual** current SoC.
- Inputs for the remaining slots: known prices, and the day-ahead forecasts for load and solar (v0). In v2, forecasts may also update during the day.
- Execute only the slots up to the next re-plan point with actual load and solar, then repeat. The horizon shrinks: 48, 47, ... slots.
- New information at each re-plan point = actual load and solar of the slots just finished → actual SoC.
- Parameter `replan_every_slots`: default 4 = every 2 h (decided after measuring runtime); 1 = every 30 min. Runtime is logged.
- **Without new information `replan` reproduces the plan**: with the same forecasts and SoC as planned, the optimal rest
  of the day is the rest of the original plan. It only differs where execution clipped the plan (tested). So v0 adds
  an **intraday error correction**: at each re-plan point the remaining load and solar forecasts are shifted by the
  error of the slot just finished, fading per slot (`decay^(h+1)`); the decay is the AR(1) coefficient of forecast
  errors measured on the warm-up days (`engine/intraday.py`). `--no-correction` runs the plain version as a reference.
- End-of-day rule in re-plans: the same floor as the plan, **relaxed to what is still reachable** at full charging
  power (late re-plans could otherwise be infeasible).
- Implemented in `engine/execute.py: replan`; `follow_plan` and `replan` share `execute_slot`. CLI: `--policy replan
  --replan-every N [--no-correction]`; `make policies` runs the comparison.

**Day-ahead plan SoC (all policies):** day D is planned at 16:30 on D-1, before D-1 ends, so the plan starts from the
SoC expected at midnight: the actual SoC at 16:30 plus the charge/discharge still intended for the rest of D-1 by
the latest plan made by 16:30: the day-ahead plan, or under `replan` the last re-plan starting at or before 16:30
(`engine/simulate.py: expected_soc_at_next_plan`). Execution then starts from the actual SoC. Under `replan` the
day-ahead plan is never executed (the first re-plan, at midnight, starts from the actual SoC), so this only sets the
"planned" SoC line kept for comparison.
The end-of-day rule is capped at the reference level so that energy left over when execution cuts a planned
discharge (e.g. at the export limit) cannot ratchet the floor up day after day (`decisions.md`).

**`rule` (optional, later)**
Follow the plan, but if actual load exceeds forecast in a high-price slot, cover the extra from the battery; if there is more solar than forecast, store it rather than export when there is room.

All policies: the end-of-day SoC from execution becomes the next day's starting SoC.

## 4. Hindsight and no-battery bill
- **Hindsight:** the same optimiser with actual load and solar, starting from the same SoC as that day's execution.
- **No battery:** same actual load and solar, no battery; import the deficit, export the surplus (respecting the export limit).

## 5. Scoring
- **End-of-day SoC fairness:** execution may end the day at a different SoC than hindsight. Value the difference at that day's average import price and adjust `bill_plan` accordingly. Document it.
  Checked on 300 real home-days (April 2025): hindsight <= adjusted plan on every day; adjustment between 0 and +£0.10.
  Over the full year it is not every day: on 69 of 189,800 exported home-days (0.036%, both policies) the adjusted
  plan beats hindsight, by at most £0.19 (−£5.00 in all, 0.019% of total regret). On each of them the plan ends
  with more energy than hindsight, and the day's average import price credits that energy above what it was worth
  that day. Left as is: negligible, and any other price would be just as arbitrary (decisions.md, 2026-12-04).
- **Period totals** (a run, a month, a season): summing the adjusted daily bills would count the credited energy twice
  (it is used again the next day). So over a period, plan = cash actually paid minus the value of the charge gained
  between the period's start and end; regret = sum of daily regrets; hindsight = plan − regret; saving = no battery −
  plan (`engine/score.py: period_totals`). Daily rows keep the per-day adjustment.
- Bills are **energy only** (import cost - export revenue); the standing charge is identical in all three bills, so it
  cancels out of saving and regret.
- **Outputs per home per day:** `date, home_id, bill_no_battery_gbp, bill_plan_gbp, bill_hindsight_gbp, saving_gbp, regret_gbp, kwh_charged, kwh_discharged, kwh_exported, kwh_curtailed`, plus the unadjusted plan bill, the SoC adjustment, start/end SoC and `soc_value_p_per_kwh` (the price the adjustment uses)
- **Half-hourly detail** for drill-down: price, load forecast/actual, solar forecast/actual, charge, discharge, SoC, import, export.

## 6. CLI and results
```
python -m engine.run --start 2025-01-01 --end 2025-12-31 --homes 20 --seed 42 --policy follow_plan --window 4
make run ARGS="--start 2025-04-01 --end 2025-04-30"   # all arguments default to engine/config.py
```
- Writes results to `outputs/<run_id>/` (parquet, gitignored) and prints a summary: fleet totals of the three bills, total saving, total regret, regret as % of potential saving.
- `<run_id>` = timestamp + policy, homes, seed, window. Files: `fleet.parquet`, `daily.parquet` (one row per home per
  day), `slots.parquet` (half-hourly detail), `config.json`, `summary.json`. Summary is also split by solar / no solar.
- Default run (full year 2025, 20 homes, `follow_plan`, ~7.5 min alone): no battery £9,908.29, plan £5,417.84,
  hindsight £4,312.95; saving £4,490.45, regret £1,104.89 = 19.7% of the potential saving.
- Notebook `notebooks/v0_results.ipynb` shows three zoom levels:
  1. Period summary (three bills, saving, regret), then month by month (bills and regret share)
  2. Day by day (three bills per day)
  3. One day, one home (48 half-hours: prices, load, solar, charge/discharge, SoC)
- Comparisons: `forecast_window_weeks` = 1, 2, 4, 8 (overall and by season); execution policy `follow_plan` vs `replan`
  (overall and by month).
- Reproduce: `make windows` (four year runs, ~30 min), `make policies` (~28 min) then `make notebook` (executes it in place). Analysis logic lives in
  `engine/results.py` (tested); charts in `notebooks/charts.py`. The notebook is committed with outputs.
- Results below are from before the 2026-12-04 forecast publication delay (decisions.md; re-run listed under "Later"),
  which raised regret by about 0.3 points. Full year 2025, 20 homes, 4-week window: saving £4,509, regret £1,086 = 19.4%. Regret by window: 22.4%
  (1 wk), 20.5% (2), 19.4% (4), 18.9% (8), the same order in every season, although longer windows lag the seasonal
  level (spring over-forecast, autumn under-forecast). `replan` every 2 h: 18.4%. Regret as a share is highest in
  months with narrow price spreads (Feb 33%).
- Across 5 fleets (`make seeds`, seeds 42-46): regret 17.8-20.0% with the 4-week window; paired vs 4 weeks, 1 week
  +2.7 points (all fleets worse), 8 weeks −0.3 (all better), `replan` every 2 h −0.7 (all better), `replan`
  every 2 h on 8 weeks −1.1 (−0.8 to −1.6, all better; mean 17.7%).
- Scenario grid (`make scenarios` = `python -m engine.scenarios --jobs 6`, `--list` shows what is done): every
  battery (mixed, 5 / 9.5 / 13.5 kWh for all homes) x solar share (0 / 50 / 100%) x policy on the 8-week window,
  fleet 42, full year, in `outputs/scenarios/<scenario id>/` (normal run folders, from the local inputs bundle).
  A fixed size is a one-value range, so every scenario has the same households and panel sizes. Finished scenarios
  are skipped. Grid values live in `engine/config.py` (`scenario_*`).
- April 2025 (first results, before the end-rule cap): windows 25.0 / 22.9 / 21.7 / 20.9%; `follow_plan` 21.7% (0.4 min); `replan` every 30
  min without correction 21.5% (6.4 min); with correction every 2 h 20.7% (2.1 min), every 30 min 18.8% (6.6 min).
  `make policies-full` reruns all three `replan` variants.

## 7. Sanity checks (must exist as tests)
- SoC never leaves `[soc_min, capacity]`; charge/discharge never exceed power limits.
- Flat price and no solar → the battery does (almost) nothing.
- Cheap night, expensive evening → charges at night, discharges in the evening.
- `bill_hindsight <= bill_no_battery` always (doing nothing is always an option).
- `bill_hindsight <= bill_plan` after the SoC fairness adjustment (small tolerance).
- No simultaneous import and export in the same slot.
- Optimiser works for any horizon length (1 to 48 slots).
