"""Bills and scoring: no battery, our plan (as executed) and perfect hindsight."""

from collections.abc import Sequence

import numpy as np
import pandas as pd

from engine.config import SimConfig
from engine.optimise import MINUTES_PER_HOUR, PENCE_PER_POUND


def bill_gbp(
    import_kwh: Sequence[float] | pd.Series,
    export_kwh: Sequence[float] | pd.Series,
    import_price_p_per_kwh: Sequence[float] | pd.Series,
    export_price_p_per_kwh: Sequence[float] | pd.Series,
) -> float:
    """Import cost minus export revenue, in pounds."""
    pence = np.dot(np.asarray(import_kwh, float), np.asarray(import_price_p_per_kwh, float)) - (
        np.dot(np.asarray(export_kwh, float), np.asarray(export_price_p_per_kwh, float))
    )
    return float(pence) / PENCE_PER_POUND


def no_battery_flows(
    load_kwh: Sequence[float] | pd.Series, solar_kwh: Sequence[float] | pd.Series, config: SimConfig
) -> pd.DataFrame:
    """Grid flows without a battery: import the deficit, export the surplus up to the limit."""
    load, solar = np.asarray(load_kwh, float), np.asarray(solar_kwh, float)
    max_export = config.export_limit_kw * config.slot_minutes / MINUTES_PER_HOUR
    net = load - solar
    surplus = np.clip(-net, 0.0, None)
    exported = np.minimum(surplus, max_export)
    index = load_kwh.index if isinstance(load_kwh, pd.Series) else None
    return pd.DataFrame(
        {
            "import_kwh": np.clip(net, 0.0, None),
            "export_kwh": exported,
            "curtailed_kwh": surplus - exported,
        },
        index=index,
    )


def soc_adjustment_gbp(
    soc_end_executed_kwh: float,
    soc_end_hindsight_kwh: float,
    import_price_p_per_kwh: Sequence[float] | pd.Series,
) -> float:
    """Value of the extra energy execution leaves in the battery compared with hindsight.

    Valued at the day's average import price; subtracted from the plan's bill (positive = credit).
    """
    average_price = float(np.mean(np.asarray(import_price_p_per_kwh, float)))
    return (soc_end_executed_kwh - soc_end_hindsight_kwh) * average_price / PENCE_PER_POUND
