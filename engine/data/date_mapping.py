"""Map simulation dates onto the Low Carbon London year (2013).

Each simulation date d uses the consumption of the LCL-year date with the same weekday and the
closest day of year, measured around the calendar (late December may map to early January). This
keeps nearby simulation days on distinct LCL days, so a forecast never sees its own target day.
Known limitation: bank holidays don't line up.
"""

from datetime import date, timedelta

from engine.config import SimConfig


def _anchor(day: date, year: int) -> date:
    """Same calendar date in `year` (29 Feb -> 28 Feb)."""
    return date(year, day.month, 28 if (day.month, day.day) == (2, 29) else day.day)


def map_to_lcl_date(day: date, config: SimConfig) -> date:
    """LCL-year date with the same weekday as `day` and the closest (circular) day of year."""
    year = config.lcl_year
    first = date(year, 1, 1)
    days_in_year = (date(year + 1, 1, 1) - first).days
    anchor_doy = (_anchor(day, year) - first).days

    def circular_distance(candidate: date) -> tuple[int, int]:
        diff = abs((candidate - first).days - anchor_doy)
        # Ties (rare) go to the candidate without wrapping around the year.
        return min(diff, days_in_year - diff), diff

    offset = (day.weekday() - first.weekday()) % 7
    candidates = [first + timedelta(days=d) for d in range(offset, days_in_year, 7)]
    return min(candidates, key=circular_distance)
