"""Response shapes. Units are in field names, as in the engine; money is GBP, energy only."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel


class RunInfo(BaseModel):
    id: str
    label: str  # e.g. "follow_plan, 4 wk"
    policy: str
    window_weeks: int
    replan_every_slots: int | None  # None for follow_plan
    intraday_correction: bool | None  # None for follow_plan
    seed: int
    homes: int
    start_date: date
    end_date: date
    days: int
    runtime_s: float


class Totals(BaseModel):
    """Period totals (see `engine.score.period_totals`). Regret share = regret / potential."""

    bill_no_battery_gbp: float
    bill_plan_gbp: float
    bill_hindsight_gbp: float
    saving_gbp: float
    regret_gbp: float
    potential_saving_gbp: float
    regret_share: float | None  # None when there is no potential saving


class GroupTotals(Totals):
    group: str  # fleet, with_solar, without_solar
    label: str
    homes: int


class RunSummary(BaseModel):
    run: RunInfo
    groups: list[GroupTotals]


class MonthTotals(Totals):
    month: int  # 1-12; a run longer than a year would merge the same month of two years
    saving_per_home_gbp: float


class DayTotals(BaseModel):
    """Fleet totals for one day. Daily bills include that day's end-of-day SoC credit, so they
    do not add up to the period totals."""

    date: date
    bill_no_battery_gbp: float
    bill_plan_gbp: float
    bill_hindsight_gbp: float
    saving_gbp: float
    regret_gbp: float
    avg_import_price_p_per_kwh: float


class Home(BaseModel):
    home_id: str
    battery_capacity_kwh: float
    battery_power_kw: float
    solar_kwp: float
    saving_gbp: float
    regret_gbp: float
    regret_share: float | None


class HomeDayTotals(BaseModel):
    """One home's bills on one day (with its battery and solar, to tell homes apart)."""

    home_id: str
    battery_capacity_kwh: float
    battery_power_kw: float
    solar_kwp: float
    bill_no_battery_gbp: float
    bill_plan_gbp: float
    bill_hindsight_gbp: float
    saving_gbp: float
    regret_gbp: float


class HomeDayRef(BaseModel):
    home_id: str
    date: date
    regret_gbp: float


class Homes(BaseModel):
    homes: list[Home]
    highest_regret_day: HomeDayRef  # where the forecast cost most: a good first drill-down


class Slot(BaseModel):
    start_local: datetime  # Europe/London, with offset
    import_price_p_per_kwh: float
    export_price_p_per_kwh: float
    load_forecast_kwh: float
    load_actual_kwh: float
    solar_forecast_kwh: float
    solar_actual_kwh: float
    planned_soc_kwh: float
    charge_kwh: float
    discharge_kwh: float
    soc_kwh: float
    import_kwh: float
    export_kwh: float
    curtailed_kwh: float
    hindsight_soc_kwh: float


class HomeDay(BaseModel):
    home_id: str
    date: date
    bill_no_battery_gbp: float
    bill_plan_gbp: float
    bill_hindsight_gbp: float
    saving_gbp: float
    regret_gbp: float
    soc_start_kwh: float
    soc_end_kwh: float
    slots: list[Slot]  # 48 half-hours (46 or 50 on clock-change days)


class Headline(BaseModel):
    """The run the web app leads with, and the baseline run on the same fleet (if saved)."""

    run: RunInfo
    baseline: RunInfo | None


class FleetResult(BaseModel):
    seed: int
    setup: str
    solar_homes: int
    saving_gbp: float
    regret_gbp: float
    regret_share: float
    saving_per_home_month_gbp: float


class SetupDifference(BaseModel):
    """Paired difference to the baseline across fleets (same seed, same homes)."""

    setup: str
    regret_share_mean: float
    regret_share_min: float
    regret_share_max: float
    saving_mean_gbp: float
    saving_min_gbp: float
    saving_max_gbp: float
    fleets: int
    fleets_lower_regret: int


class FleetComparison(BaseModel):
    baseline: str
    seeds: list[int]
    results: list[FleetResult]
    differences: list[SetupDifference]


class SandboxLimits(BaseModel):
    """What a sandbox run may ask for; `defaults` pre-fills the form."""

    first_date: date
    last_date: date
    max_days: int
    max_homes_follow_plan: int
    max_homes_replan: int
    windows_weeks: list[int]
    battery_capacity_kwh_min: float
    battery_capacity_kwh_max: float
    battery_power_kw_min: float
    battery_power_kw_max: float
    replan_every_slots: int
    defaults: dict[str, Any]


class SandboxStatus(BaseModel):
    id: str
    status: Literal["queued", "running", "done", "failed"]
    queue_place: int | None = None  # runs ahead of this one, when queued
    error: str | None = None  # when failed
    run: RunInfo | None = None  # when done: read results under /sandbox/runs/{id}/...


class ScenarioRun(BaseModel):
    """One precomputed scenario: its grid settings and period totals."""

    id: str
    battery_capacity_kwh: float | None  # None = mixed fleet (sizes vary by home)
    battery_power_kw: float | None
    solar_share: float
    policy: str
    summary: RunSummary


class StaticIndex(BaseModel):
    """Entry point of the static export (`index.json`): what runs exist and how to read them."""

    headline: Headline
    comparison: FleetComparison | None
    runs: list[RunInfo]  # every exported run (headline, baseline and scenarios)
    full_detail: list[str]  # run ids with half-hours for every home-day
    sample_days: list[date]  # days with half-hours in every run
    scenario_window_weeks: int
    scenarios: list[ScenarioRun]
