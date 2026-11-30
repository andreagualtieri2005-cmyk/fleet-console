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
    average_price = soc_value_p_per_kwh(import_price_p_per_kwh)
    return (soc_end_executed_kwh - soc_end_hindsight_kwh) * average_price / PENCE_PER_POUND


def soc_value_p_per_kwh(import_price_p_per_kwh: Sequence[float] | pd.Series) -> float:
    """Value of stored energy at the end of a day: the day's average import price."""
    return float(np.mean(np.asarray(import_price_p_per_kwh, float)))


PERIOD_COLUMNS = [
    "date", "home_id", "bill_no_battery_gbp", "bill_plan_unadjusted_gbp", "regret_gbp",
    "soc_start_kwh", "soc_end_kwh", "soc_value_p_per_kwh",
]  # fmt: skip


def period_totals(daily: pd.DataFrame) -> dict[str, float]:
    """Three bills, saving and regret over a run of consecutive days (any set of homes).

    Daily rows credit the plan with the energy it leaves in the battery above hindsight's level
    (`soc_adjustment_gbp`); that energy is used again the next day, so summing adjusted daily bills
    counts it twice. Over a period instead:
    - plan = what was actually paid, minus the value of the charge gained between the period's
      start and end (valued at the last day's price);
    - regret = sum of daily regrets (each day's hindsight starts from the plan's SoC, so it is fair
      day by day);
    - hindsight = plan - regret (equivalently: the daily hindsight bills, paying for the energy each
      new day hands them and crediting their own end-of-period charge);
    - saving = no battery - plan; potential = saving + regret.
    """
    missing = [c for c in PERIOD_COLUMNS if c not in daily]
    if missing:
        raise ValueError(f"daily rows lack {missing} (re-run with the current engine)")
    ordered = daily.sort_values("date")
    per_home = ordered.groupby("home_id").agg(
        soc_first=("soc_start_kwh", "first"),
        soc_last=("soc_end_kwh", "last"),
        price_last=("soc_value_p_per_kwh", "last"),
    )
    stored_gbp = (
        float(((per_home["soc_last"] - per_home["soc_first"]) * per_home["price_last"]).sum())
        / PENCE_PER_POUND
    )
    no_battery = float(daily["bill_no_battery_gbp"].sum())
    plan = float(daily["bill_plan_unadjusted_gbp"].sum()) - stored_gbp
    regret = float(daily["regret_gbp"].sum())
    hindsight = plan - regret
    saving = no_battery - plan
    potential = saving + regret
    return {
        "bill_no_battery_gbp": no_battery,
        "bill_plan_gbp": plan,
        "bill_hindsight_gbp": hindsight,
        "saving_gbp": saving,
        "regret_gbp": regret,
        "potential_saving_gbp": potential,
        "regret_share_of_potential": regret / potential if potential else 0.0,
    }
