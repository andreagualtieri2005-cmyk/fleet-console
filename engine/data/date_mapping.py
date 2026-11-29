"""Map simulation dates onto the Low Carbon London year (2013).

Each simulation date d uses the consumption of the LCL-year date with the same weekday and the
closest day of year. Known limitation: bank holidays don't line up.
"""

from datetime import date, timedelta

from engine.config import SimConfig

WEEK_DAYS = 7


def map_to_lcl_date(day: date, config: SimConfig) -> date:
    """LCL-year date with the same weekday as `day` and the closest day of year."""
    year = config.lcl_year
    # Same calendar date in the LCL year (29 Feb -> 28 Feb).
    anchor = date(year, day.month, min(day.day, 28 if day.month == 2 else day.day))
    shift = (day.weekday() - anchor.weekday() + 3) % WEEK_DAYS - 3  # in -3..3
    mapped = anchor + timedelta(days=shift)
    if mapped.year < year:
        mapped += timedelta(days=WEEK_DAYS)
    elif mapped.year > year:
        mapped -= timedelta(days=WEEK_DAYS)
    return mapped
