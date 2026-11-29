"""Inputs for one home's day, shared by the daily loop and the execution policies."""

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class DayInputs:
    """Everything known about one home's day. All series share the day's slot index (UTC)."""

    import_price_p_per_kwh: pd.Series
    export_price_p_per_kwh: pd.Series
    load_forecast_kwh: pd.Series
    load_actual_kwh: pd.Series
    solar_forecast_kwh: pd.Series
    solar_actual_kwh: pd.Series

    def __post_init__(self) -> None:
        index = self.import_price_p_per_kwh.index
        for name, series in vars(self).items():
            if not series.index.equals(index):
                raise ValueError(f"{name} is not on the same slot index as the prices")

    def __len__(self) -> int:
        return len(self.import_price_p_per_kwh)
