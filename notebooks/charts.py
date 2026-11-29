"""Charts for the results notebook (matplotlib, static so they render on GitHub).

Colour follows the entity everywhere: no battery = blue, plan = orange, hindsight = aqua (validated
together for colour-blind separation, all pairs), regret = violet (never shown next to blue).
Text uses ink colours, not series colours. One y-axis per chart; related measures with different
units go in stacked panels (small multiples), never on a second axis.
"""

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

COLORS = {
    "no_battery": "#257de0",
    "plan": "#f47230",
    "hindsight": "#00b894",
    "regret": "#6a4ce2",
    "ink": "#191919",
    "ink_secondary": "#666666",
    "grid": "#e7e7e7",
    "axis": "#c2c2c2",
}
BILL_SERIES = [
    ("no_battery_gbp", "No battery", COLORS["no_battery"]),
    ("plan_gbp", "Our plan", COLORS["plan"]),
    ("hindsight_gbp", "Hindsight", COLORS["hindsight"]),
]
LINE_WIDTH = 1.6


def gbp(value: float) -> str:
    """'£1,234' / '−£125' (true minus sign before the currency symbol)."""
    return f"{'−' if value < 0 else ''}£{abs(value):,.0f}"


BAR_GAP = 0.06  # share of a bar slot left empty between adjacent bars


def apply_style() -> None:
    """Recessive hairline grid and axes, system sans, ink-coloured text."""
    plt.rcParams.update(
        {
            "figure.dpi": 110,
            "figure.facecolor": "#ffffff",
            "axes.facecolor": "#ffffff",
            "font.family": "sans-serif",
            "font.sans-serif": ["Helvetica Neue", "Segoe UI", "Arial", "DejaVu Sans"],
            "font.size": 9.5,
            "text.color": COLORS["ink"],
            "axes.labelcolor": COLORS["ink_secondary"],
            "axes.edgecolor": COLORS["axis"],
            "axes.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "grid.color": COLORS["grid"],
            "grid.linewidth": 0.6,
            "grid.linestyle": "-",
            "xtick.color": COLORS["ink_secondary"],
            "ytick.color": COLORS["ink_secondary"],
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "legend.frameon": False,
        }
    )


def _zero_line(ax) -> None:
    ax.axhline(0, color=COLORS["axis"], linewidth=0.8, zorder=1)


def period_bars(table: pd.DataFrame):
    """Three bills per group (fleet / with solar / without solar), grouped bars."""
    fig, ax = plt.subplots(figsize=(8, 3.8))
    groups = list(table.index)
    width = (1 - 0.3) / len(BILL_SERIES)
    for i, (column, label, color) in enumerate(BILL_SERIES):
        xs = [g + (i - 1) * width for g in range(len(groups))]
        values = table[column].to_numpy()
        ax.bar(xs, values, width=width * (1 - BAR_GAP), color=color, label=label, zorder=2)
        for x, v in zip(xs, values, strict=True):
            ax.annotate(
                gbp(v),
                (x, v),
                xytext=(0, 3 if v >= 0 else -11),
                textcoords="offset points",
                ha="center",
                fontsize=8,
                color=COLORS["ink_secondary"],
            )
    _zero_line(ax)
    ax.set_xticks(range(len(groups)), [f"{g}\n({table.loc[g, 'homes']} homes)" for g in groups])
    ax.set_ylabel("Energy bill, £")
    ax.set_title("Three bills for the period")
    ax.legend(loc="upper right", ncols=3)
    ax.margins(y=0.15)
    fig.tight_layout()
    return fig


def daily_bills(table: pd.DataFrame):
    """Fleet bills per day: three lines with end labels."""
    fig, ax = plt.subplots(figsize=(9, 3.6))
    columns = {"no_battery_gbp": "bill_no_battery_gbp", "plan_gbp": "bill_plan_gbp"}
    columns["hindsight_gbp"] = "bill_hindsight_gbp"
    x = pd.to_datetime(pd.Series(table.index))
    for key, label, color in BILL_SERIES:
        y = table[columns[key]].to_numpy()
        ax.plot(x, y, color=color, linewidth=LINE_WIDTH, label=label, zorder=2)
        ax.annotate(
            label, (x.iloc[-1], y[-1]), xytext=(6, 0), textcoords="offset points",
            va="center", fontsize=8, color=COLORS["ink_secondary"],
        )  # fmt: skip
    _zero_line(ax)
    ax.set_ylabel("Fleet energy bill, £/day")
    ax.set_title("Three bills, day by day", pad=22)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncols=3, borderaxespad=0.2)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.margins(x=0.01)
    fig.tight_layout()
    return fig


def daily_regret_and_price(table: pd.DataFrame):
    """Regret per day above the day's average import price (two panels, shared dates)."""
    fig, (top, bottom) = plt.subplots(
        2, 1, figsize=(9, 4.4), sharex=True, gridspec_kw={"height_ratios": [3, 2]}
    )
    x = pd.to_datetime(pd.Series(table.index))
    top.bar(x, table["regret_gbp"], width=0.8, color=COLORS["regret"], zorder=2)
    worst = table["regret_gbp"].idxmax()
    top.annotate(
        f"£{table.loc[worst, 'regret_gbp']:.2f}",
        (pd.Timestamp(worst), table.loc[worst, "regret_gbp"]),
        xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8,
        color=COLORS["ink_secondary"],
    )  # fmt: skip
    top.set_title("Regret per day (fleet): cost of forecast errors")
    top.set_ylabel("£/day")
    bottom.plot(
        x, table["avg_import_p_per_kwh"], color=COLORS["ink_secondary"], linewidth=LINE_WIDTH
    )
    bottom.set_title("Average Agile import price", fontsize=10)
    bottom.set_ylabel("p/kWh")
    bottom.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.tight_layout()
    return fig


def home_day(slots: pd.DataFrame, title: str):
    """One home, one day: prices, load, solar, battery flows and battery level."""
    has_solar = slots["solar_actual_kwh"].sum() > 0
    panels = ["prices", "load"] + (["solar"] if has_solar else []) + ["flows", "soc"]
    fig, axes = plt.subplots(len(panels), 1, figsize=(9, 2.0 * len(panels)), sharex=True)
    ax = dict(zip(panels, axes, strict=True))
    x = slots.index
    step = {"drawstyle": "steps-post", "linewidth": LINE_WIDTH}

    ax["prices"].plot(
        x, slots["import_price_p_per_kwh"], color=COLORS["ink"], label="Import", **step
    )
    ax["prices"].plot(
        x, slots["export_price_p_per_kwh"], color=COLORS["ink_secondary"], label="Export",
        linestyle=(0, (4, 2)), **step,
    )  # fmt: skip
    ax["prices"].set_ylabel("p/kWh")
    ax["prices"].set_title(title)
    ax["prices"].legend(loc="upper left", ncols=2)

    for name, column in [("load", "load"), ("solar", "solar")]:
        if name not in ax:
            continue
        a = ax[name]
        a.plot(x, slots[f"{column}_actual_kwh"], color=COLORS["ink"], label="Actual", **step)
        a.plot(
            x, slots[f"{column}_forecast_kwh"], color=COLORS["ink_secondary"], label="Forecast",
            linestyle=(0, (4, 2)), **step,
        )  # fmt: skip
        a.set_ylabel(f"{name.capitalize()}, kWh")
        a.legend(loc="upper left", ncols=2)

    width = pd.Timedelta(minutes=30) * (1 - BAR_GAP)
    a = ax["flows"]
    a.bar(x, slots["charge_kwh"], width=width, align="edge", color=COLORS["plan"], zorder=2)
    a.bar(x, -slots["discharge_kwh"], width=width, align="edge", color=COLORS["plan"], zorder=2)
    _zero_line(a)
    a.set_ylabel("Charge (+) / discharge (−), kWh", fontsize=8)

    a = ax["soc"]
    same = (slots["soc_kwh"] - slots["planned_soc_kwh"]).abs().max() < 1e-3
    a.plot(x, slots["soc_kwh"], color=COLORS["plan"],
           label="Executed (= planned)" if same else "Executed", **step)  # fmt: skip
    if not same:
        a.plot(
            x, slots["planned_soc_kwh"], color=COLORS["plan"], label="Planned",
            linestyle=(0, (4, 2)), **step,
        )  # fmt: skip
    a.plot(x, slots["hindsight_soc_kwh"], color=COLORS["hindsight"], label="Hindsight", **step)
    a.set_ylabel("Battery, kWh")
    a.legend(loc="upper left", ncols=3)
    a.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=x.tz))
    fig.tight_layout()
    return fig


def window_comparison(table: pd.DataFrame):
    """Regret share and load-forecast bias per forecast window (two panels, one axis each)."""
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.4))
    labels = [f"{w} wk" for w in table.index]
    left.bar(labels, table["regret_share"] * 100, width=0.6, color=COLORS["regret"], zorder=2)
    for i, v in enumerate(table["regret_share"] * 100):
        left.annotate(f"{v:.1f}%", (i, v), xytext=(0, 3), textcoords="offset points",
                      ha="center", fontsize=8, color=COLORS["ink_secondary"])  # fmt: skip
    left.set_title("Regret, % of potential saving")
    left.set_ylabel("%")
    left.margins(y=0.15)

    right.bar(
        labels, table["load_bias_daily_kwh"], width=0.6, color=COLORS["ink_secondary"], zorder=2
    )
    for i, v in enumerate(table["load_bias_daily_kwh"]):
        right.annotate(f"{v:+.2f}", (i, v), xytext=(0, 3), textcoords="offset points",
                       ha="center", fontsize=8, color=COLORS["ink_secondary"])  # fmt: skip
    _zero_line(right)
    right.set_title("Load forecast bias, kWh/home/day")
    right.set_ylabel("kWh")
    right.margins(y=0.15)
    fig.tight_layout()
    return fig


def policy_comparison(table: pd.DataFrame):
    """Regret share and runtime per execution policy (two panels, one axis each)."""
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.5, 3.6))
    labels = [label.replace(", ", ",\n").replace("replan ", "replan\n") for label in table.index]
    left.bar(labels, table["regret_share"] * 100, width=0.6, color=COLORS["regret"], zorder=2)
    for i, v in enumerate(table["regret_share"] * 100):
        left.annotate(f"{v:.1f}%", (i, v), xytext=(0, 3), textcoords="offset points",
                      ha="center", fontsize=8, color=COLORS["ink_secondary"])  # fmt: skip
    left.set_title("Regret, % of potential saving")
    left.set_ylabel("%")
    left.margins(y=0.15)

    minutes = table["runtime_s"] / 60
    right.bar(labels, minutes, width=0.6, color=COLORS["ink_secondary"], zorder=2)
    for i, v in enumerate(minutes):
        right.annotate(f"{v:.1f}", (i, v), xytext=(0, 3), textcoords="offset points",
                       ha="center", fontsize=8, color=COLORS["ink_secondary"])  # fmt: skip
    right.set_title("Runtime for the whole run, minutes")
    right.set_ylabel("min")
    right.margins(y=0.15)
    for ax in (left, right):
        ax.tick_params(axis="x", labelsize=8)
    fig.tight_layout()
    return fig


WINDOW_RAMP = ["#84b9f3", "#519ced", "#2370cd", "#0f4a96"]  # ordinal blue: 1, 2, 4, 8 weeks
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def monthly_view(table: pd.DataFrame):
    """Fleet bills per month (top) and regret share per month (bottom)."""
    fig, (top, bottom) = plt.subplots(
        2, 1, figsize=(9, 5.6), sharex=True, gridspec_kw={"height_ratios": [3, 2]}
    )
    x = [MONTHS[m - 1] for m in table.index]
    columns = ["bill_no_battery_gbp", "bill_plan_gbp", "bill_hindsight_gbp"]
    for column, (_, label, color) in zip(columns, BILL_SERIES, strict=True):
        y = table[column].to_numpy()
        top.plot(x, y, color=color, linewidth=LINE_WIDTH, marker="o", markersize=4, label=label)
        top.annotate(label, (len(x) - 1, y[-1]), xytext=(6, 0), textcoords="offset points",
                     va="center", fontsize=8, color=COLORS["ink_secondary"])  # fmt: skip
    _zero_line(top)
    top.set_title("Three bills, month by month", pad=22)
    top.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncols=3, borderaxespad=0.2)
    top.set_ylabel("Fleet energy bill, £/month")

    shares = table["regret_share"].to_numpy() * 100
    bottom.bar(x, shares, width=0.6, color=COLORS["regret"], zorder=2)
    for i, v in enumerate(shares):
        bottom.annotate(f"{v:.0f}%", (i, v), xytext=(0, 3), textcoords="offset points",
                        ha="center", fontsize=8, color=COLORS["ink_secondary"])  # fmt: skip
    bottom.set_title("Regret, % of potential saving", fontsize=10)
    bottom.set_ylabel("%")
    bottom.margins(y=0.2)
    fig.tight_layout()
    return fig


def _grouped_by_window(ax, table: pd.DataFrame, fmt: str) -> None:
    periods, windows = list(table.index), list(table.columns)
    width = 0.8 / len(windows)
    for i, (window, color) in enumerate(zip(windows, WINDOW_RAMP, strict=False)):
        xs = [p + (i - (len(windows) - 1) / 2) * width for p in range(len(periods))]
        ax.bar(xs, table[window], width=width * (1 - BAR_GAP), color=color, label=window, zorder=2)
    ax.set_xticks(range(len(periods)), periods)
    _zero_line(ax)
    ax.margins(y=0.15)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: fmt.format(v)))


def windows_by_season(regret: pd.DataFrame, bias: pd.DataFrame):
    """Regret share and load-forecast bias per season, one bar per forecast window."""
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 3.8))
    _grouped_by_window(left, regret * 100, "{:.0f}%")
    left.set_title("Regret, % of potential saving", pad=22)
    left.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncols=4, borderaxespad=0.2,
                title=None, fontsize=8)  # fmt: skip
    _grouped_by_window(right, bias, "{:+.1f}")
    right.set_title("Load forecast bias, kWh/home/day", pad=22)
    fig.tight_layout()
    return fig


def policies_by_month(shares: pd.DataFrame):
    """Regret share per month for each execution policy (lines with end labels)."""
    fig, ax = plt.subplots(figsize=(9, 3.4))
    x = [MONTHS[m - 1] for m in shares.index]
    styles = {0: (COLORS["ink_secondary"], (0, (4, 2))), 1: (COLORS["regret"], "-")}
    for i, label in enumerate(shares.columns):
        color, style = styles.get(i, (COLORS["ink"], "-"))
        y = shares[label].to_numpy() * 100
        ax.plot(x, y, color=color, linestyle=style, linewidth=LINE_WIDTH, marker="o",
                markersize=4, label=label)  # fmt: skip
        ax.annotate(label, (len(x) - 1, y[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=8, color=COLORS["ink_secondary"])  # fmt: skip
    ax.set_title("Regret by month: day-ahead plan vs re-planning", pad=22)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncols=2, borderaxespad=0.2)
    ax.set_ylabel("% of potential saving")
    ax.set_ylim(bottom=0)
    fig.tight_layout()
    return fig


def across_fleets(table: pd.DataFrame, setups: list[str]):
    """Regret share per run setup: one thin gray line per fleet (paired), the mean in violet.

    Fleets are not labelled on the chart (the notebook table lists them).
    """
    wide = table.pivot(index="seed", columns="setup", values="regret_share")[setups] * 100
    fig, ax = plt.subplots(figsize=(9, 3.6))
    x = range(len(setups))
    for _, row in wide.iterrows():
        ax.plot(x, row.to_numpy(), color=COLORS["axis"], linewidth=1, marker="o", markersize=4,
                zorder=1)  # fmt: skip
    mean = wide.mean().to_numpy()
    ax.plot(x, mean, color=COLORS["regret"], linewidth=LINE_WIDTH, marker="o", markersize=8,
            zorder=2, label=f"Mean of {len(wide)} fleets")  # fmt: skip
    for i, v in enumerate(mean):
        ax.annotate(f"{v:.1f}%", (i, v), xytext=(14, 0), textcoords="offset points", va="center",
                    fontsize=9, color=COLORS["ink"], zorder=3,
                    bbox={"boxstyle": "round,pad=0.2", "fc": "white", "ec": "none"})  # fmt: skip
    ax.set_xlim(-0.3, len(setups) - 0.4)
    ax.set_xticks(list(x), [s.replace(", ", "\n") for s in setups])
    ax.set_title("Regret by setup across fleets (gray: one line per fleet)", pad=22)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), borderaxespad=0.2)
    ax.set_ylabel("% of potential saving")
    fig.tight_layout()
    return fig
