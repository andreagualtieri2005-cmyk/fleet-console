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
- 2026-11-26: First simulation period is 1-30 Apr 2025, with the 4 weeks before as warm-up (first set as 3-31 Mar; now derived from the forecast window, see below); extend to full-year 2025 later. Why: one month is enough to validate the pipeline before scaling up, and Agile prices and Open-Meteo previous runs both cover 2025.
- 2026-11-26: Day-ahead solar forecast comes from Open-Meteo's Previous Runs API (`shortwave_radiation_previous_day1`), not the Historical Forecast API. Why: Previous Runs holds forecasts actually issued the day before; Historical Forecast stitches together short-range forecasts and would flatter the plan. Verified available for London over the first period.
- 2026-11-26: Strict forecast cutoff: `previous_dayN` for hour t is treated as issued at t - N days; for each hour we use `previous_day1` if issued by the plan time (day D-1 at `plan_time_local`, default 16:30 Europe/London, in `config.py`), otherwise `previous_day2`. Tested: no forecast used for planning is issued after the plan time. Why: `previous_day1` is offset hour by hour, so for hours after ~16:30 it comes from a run made after the plan, a look-ahead.
- 2026-11-26: Known simplification: issue time = model initialisation time; the few hours between a run starting and its data being published are not modelled. Why: Open-Meteo doesn't expose per-run publication times.
- 2026-11-26: Agile product per slot = the home (non-`-BB-`) Agile product on sale at that moment; newest wins if two overlap. Why: it's the tariff a new customer would have been on at the time, and it stitches version changes automatically.
- 2026-11-26: Import prices include VAT (5%); export has none. Why: that's what a household actually pays and receives.
- 2026-11-26: Price client handles 46/50-slot clock-change days and fails loudly on any missing or duplicate slot. Why: silent gaps would corrupt bills. Whether the engine plans variable-length days is still open (step 5).
- 2026-11-26: Octopus responses are cached per tariff and UTC month, only once the month is complete. Why: published prices never change, so complete months are safe to keep; partial months must be refetched.
- 2026-11-29: Low Carbon London is used under CC BY 4.0, credited to UK Power Networks / London Datastore. Why: the licence requires attribution; the data is never redistributed (gitignored).
- 2026-11-29: LCL timestamps are treated as UTC, start of half-hour. Why: verified on the data (no 46/50-reading days, and behaviour shifts by an hour in timestamp terms at both clock changes).
- 2026-11-29: Subset = seeded random 200 of the 4,005 Std households with >= 98% valid 2013 readings. Why: reproducible, and coverage is high enough that filling is rare.
- 2026-11-29: Gaps <= 2 half-hours are interpolated; longer gaps copy the same slot a week earlier (or later). Readings < 0 or > 10 kWh per half-hour count as missing. Why: keeps every home a complete year with realistic shapes; filled counts are saved per home for transparency.
- 2026-11-29: Weekday-matched 2013 date = closest day of year measured around the calendar (late December may map to early January 2013). Replaces "stay inside 2013 by shifting back", which mapped e.g. 24 and 31 Dec 2025 onto the same 2013 day, letting a forecast see its own target day. Why: tested that a day and its 8 previous weeks always map to distinct 2013 days. Bank holidays are not aligned (known limitation).
- 2026-11-29: Weather models pinned: forecast `ecmwf_ifs025` (Previous Runs), actual `ecmwf_ifs` (Historical Weather). Why: Open-Meteo's default uses the UK Met Office model for London, which has no `previous_day2`, so the strict cutoff would silently mix two models within a day; ECMWF has both leads and its error grows with lead time as real skill should.
- 2026-11-29: Known simplification: "actual" irradiance is ECMWF analysis (model output), not ground measurement, so forecast errors are probably understated. Why accepted: no free ground-measured irradiance for London covers 2025 in this form; the gap is recorded.
- 2026-11-29: ECMWF runs every 6 h, so `previous_dayN` comes from the latest run at or before T - N days; treating T - N days as the issue time is an upper bound (conservative for the cutoff).
- 2026-11-29: Hourly radiation (mean over the preceding hour) is given to both half-hours of that hour, not interpolated. Why: conserves energy and doesn't shift sunshine by 30 min.
- 2026-11-29: Solar = horizontal irradiance x kWp x performance ratio 0.8; no tilt, orientation or temperature effects. Why: enough for v0 bills; documented as a simplification.
- 2026-11-29: Open-Meteo data (CC BY 4.0) is used through the free API, which is for non-commercial use. Why: fine for a demo; a commercial deployment would need their paid API.
- 2026-11-29: The battery may export energy charged from the grid (pure arbitrage). Why: Agile Outgoing allows it and real Agile battery owners do it; the export limit still applies.
- 2026-11-29: Clock-change days (46/50 slots) are planned like any other day. Why: the optimiser takes any horizon, so supporting them costs nothing; prices, weather and LCL already give 46/50-slot local days.
- 2026-11-29: Two binaries per slot: no import+export, no charge+discharge. Why: with negative prices the plain LP does both to consume paid energy; neither is physically possible for one meter or one battery.
- 2026-11-29: Solar curtailment is an optimiser variable. Why: without it, high solar plus the export limit can make the problem infeasible; with negative prices switching solar off is also the real best action.
- 2026-11-29: Import limited to 23 kW (100 A at 230 V). Why: physically realistic, and a finite bound is needed for the grid binary.
- 2026-11-29: An infeasible plan raises an error rather than relaxing constraints. Why: silent relaxation would hide bugs. Note for step 10: late-day re-plans may not be able to meet the end-of-day rule; decide how to handle it then.
- 2026-11-29: Warm-up is derived from the forecast window (`forecast_window_weeks` x 7 days before the start; 4-31 Mar 2025 for 4 weeks). Why: warm-up needs only consumption, which exists for any date via the 2013 mapping, so the 1/2/4/8-week comparison needs no extra data. Price and weather fetches now start at the simulation start.
- 2026-11-29: Load forecasts use each past day's own mapped actual load, aligned by local clock time; repeated hours reuse the first occurrence, missing hours reuse the previous slot. Why: the forecast sees exactly what "happened" in the simulation, and routines stay at the same clock time across clock changes.
- 2026-11-29: Finding, rule unchanged: the same-weekday mean over-forecasts April 2025 load by ~15% with a 4-week window (more with longer windows), because demand falls through spring. Why unchanged: `data.md` fixes the v0 rule; the trade-off between noise and seasonal bias is measured in step 9.
- 2026-11-29: Execution at the export limit reduces battery discharge first, then curtails solar (reversed from the order first agreed). Why: curtailing solar wastes free energy while the battery keeps emptying; reducing discharge keeps that energy stored, and hindsight would always choose it.
- 2026-11-29: `follow_plan` also follows planned solar curtailment (capped at actual solar). Why: at negative prices curtailment is a deliberate control action; without it a perfect forecast still showed regret.
- 2026-11-29: The plan for day D starts from the actual end SoC of day D-1. Why: under `follow_plan` that SoC is fully determined by D-1's plan, so it is known at the 16:30 plan time. Under `replan` (step 10) it is not, so that policy will need the expected SoC instead.
- 2026-11-29: Bills are energy only, no standing charge. Why: the standing charge is identical in all three bills and cancels out of saving and regret; totals are therefore not full household bills.
- 2026-11-29: SoC fairness stays at the day's average import price, as specified. Why: measured on 300 real home-days, hindsight <= adjusted plan on every day (adjustment 0 to +£0.10), so no stricter valuation is needed.
- 2026-11-29: Default fleet = 20 homes (seed 42). Why: an April run takes ~25 s, so the 4-window comparison (step 9) and `replan` (step 10) stay within minutes; `--homes` up to 200 for final results (~5 min with `follow_plan`).
- 2026-11-29: Battery capacity, power and solar kWp drawn uniformly from the configured ranges, rounded to 0.1; power independent of capacity. Why: simple and transparent; real product sizes are discrete but cover similar ranges.
- 2026-11-29: Results notebook uses static matplotlib charts and is committed with its outputs. Why: renders on GitHub and feeds the v0 README; it holds only aggregated results and one home-day, no raw datasets (`outputs/` stays gitignored).
- 2026-11-29: Chart colours follow the entity across the notebook: no battery blue, plan orange, hindsight aqua (validated together for colour-blind separation), regret violet (never on a chart with blue, which it fails against). One y-axis per chart; values also shown as labels and tables.
- 2026-11-29: Finding: longer load-forecast windows lower regret (25.4% at 1 week to 21.4% at 8) despite larger spring over-forecast. Why it happens: the half-hour shape improves with more history, and over-forecasting makes the battery keep energy for the evening peak, which is the cheaper error. One month and 20 homes only; not yet tested across seeds or seasons.

## Tooling
- 2026-11-26: uv for envs and the lockfile, ruff for lint and format, pytest for tests, hatchling as build backend. Why: fast, standard, and only one config file (`pyproject.toml`).
- 2026-11-26: No runtime dependencies until a step needs one; each is added with a reason. Why: keeps the engine lean and every dependency justified.
- 2026-11-26: Added `requests` (HTTP for the data clients) and `pandas` (half-hourly series; needed for parquet from step 3). Tests inject a fake HTTP getter instead of adding a mocking library.
- 2026-11-29: Added `pyarrow`. Why: pandas needs it to read and write parquet.
- 2026-11-29: Added `pulp` (4.x) and `highspy`. Why: readable MILP formulation (as `engine.md` specifies) with the fast HiGHS solver. PuLP 4 changed its API (`problem.add_variable`, `LpSolveStatus`).
- 2026-11-29: Added dev-only `matplotlib`, `ipykernel`, `nbclient`. Why: charts, running the notebook in an editor, and executing it from `make notebook`. The engine itself gains no dependency.

## Later (not in v0)
- FastAPI + Next.js sandbox (v1)
- LightGBM forecaster, intraday forecast updates, live daily mode, ops console with fault injection, battery wear cost (v2)
