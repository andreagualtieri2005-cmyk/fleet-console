"""Time helpers: local days and plan time, returned as UTC datetimes."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from engine.config import SimConfig


def plan_time_utc(day: date, config: SimConfig) -> datetime:
    """Moment (UTC) at which `day` is planned: day-1 at `config.plan_time_local`, local time."""
    local = datetime.combine(day - timedelta(days=1), config.plan_time_local)
    return local.replace(tzinfo=ZoneInfo(config.timezone)).astimezone(UTC)


def local_midnight_utc(day: date, config: SimConfig) -> datetime:
    """Start of the local calendar `day`, in UTC."""
    tz = ZoneInfo(config.timezone)
    return datetime.combine(day, datetime.min.time(), tzinfo=tz).astimezone(UTC)


def slots_utc(start: date, end: date, config: SimConfig) -> list[datetime]:
    """UTC start of every settlement slot from local `start` to local `end`, inclusive.

    A local day has 48 half-hour slots, or 46/50 on clock-change days.
    """
    first = local_midnight_utc(start, config)
    stop = local_midnight_utc(end + timedelta(days=1), config)
    step = timedelta(minutes=config.slot_minutes)
    return [first + i * step for i in range(int((stop - first) / step))]


def start_of_month(moment: datetime) -> datetime:
    """Start of the calendar month containing `moment` (same time zone)."""
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def next_month(start: datetime) -> datetime:
    """Start of the month after the month starting at `start`."""
    return (start + timedelta(days=32)).replace(day=1)


def local_day_hours_utc(day: date, config: SimConfig) -> list[datetime]:
    """UTC start of every hour in the local calendar `day`.

    23 or 25 hours on clock-change days, otherwise 24.
    """
    start = local_midnight_utc(day, config)
    end = local_midnight_utc(day + timedelta(days=1), config)
    n_hours = int((end - start) / timedelta(hours=1))
    return [start + timedelta(hours=h) for h in range(n_hours)]
