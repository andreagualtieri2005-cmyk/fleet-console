"""Time helpers: local days and plan time, returned as UTC datetimes."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from engine.config import SimConfig


def plan_time_utc(day: date, config: SimConfig) -> datetime:
    """Moment (UTC) at which `day` is planned: day-1 at `config.plan_time_local`, local time."""
    local = datetime.combine(day - timedelta(days=1), config.plan_time_local)
    return local.replace(tzinfo=ZoneInfo(config.timezone)).astimezone(UTC)


def local_day_hours_utc(day: date, config: SimConfig) -> list[datetime]:
    """UTC start of every hour in the local calendar `day`.

    23 or 25 hours on clock-change days, otherwise 24.
    """
    tz = ZoneInfo(config.timezone)
    start = datetime.combine(day, datetime.min.time(), tzinfo=tz).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=tz).astimezone(UTC)
    n_hours = int((end - start) / timedelta(hours=1))
    return [start + timedelta(hours=h) for h in range(n_hours)]
