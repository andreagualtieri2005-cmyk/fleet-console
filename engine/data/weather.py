"""Open-Meteo weather: day-ahead forecast selection (the API client itself comes in step 4).

Open-Meteo's Previous Runs API gives, for each hour t, `<variable>_previous_dayN` = the value
from the model run made N x 24 h before t. We treat `t - N days` as that forecast's issue time.
For planning day D, we use the freshest lead whose issue time is at or before the plan time.
"""

from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta

from engine.clock import plan_time_utc
from engine.config import SimConfig


def forecast_issue_time_utc(target_utc: datetime, lead_days: int) -> datetime:
    """Issue time of the `previous_day{lead_days}` forecast for hour `target_utc`."""
    return target_utc - timedelta(days=lead_days)


def day_ahead_lead_days(target_utc: datetime, day: date, config: SimConfig) -> int:
    """Freshest lead (from `config.forecast_lead_days`) issued at or before the plan time for `day`.

    Raises ValueError if no configured lead was issued in time.
    """
    plan_utc = plan_time_utc(day, config)
    for lead in sorted(config.forecast_lead_days):
        if forecast_issue_time_utc(target_utc, lead) <= plan_utc:
            return lead
    raise ValueError(f"No forecast lead in {config.forecast_lead_days} issued by {plan_utc}")


def select_day_ahead(
    targets_utc: Sequence[datetime],
    values_by_lead: Mapping[int, Sequence[float]],
    day: date,
    config: SimConfig,
) -> list[float]:
    """Pick, for each hour of `day`, the value from the freshest lead issued by the plan time.

    `values_by_lead[n][i]` is the `previous_day{n}` value for `targets_utc[i]`.
    """
    return [
        values_by_lead[day_ahead_lead_days(t, day, config)][i] for i, t in enumerate(targets_utc)
    ]
