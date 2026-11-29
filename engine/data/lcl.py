"""Low Carbon London smart-meter data (UK Power Networks, London Datastore, CC BY 4.0).

Downloads the partitioned zip once, picks a seeded subset of standard-tariff households with good
coverage in one year, cleans them, and saves parquet to `processed_dir`:
- `lcl_<year>.parquet`: household_id, start_utc, energy_kwh (complete half-hourly year per home)
- `lcl_<year>_households.parquet`: per-home coverage and how many slots were filled

LCL timestamps are UTC and mark the start of each half-hour (checked on the 2013 clock changes).

Run `python -m engine.data.lcl` (or `make data`).
"""

import zipfile
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from engine.config import SimConfig
from engine.data.lcl_clean import fill_gaps, gap_lengths, mark_invalid

COLUMNS = ["household_id", "tariff_group", "timestamp", "energy_kwh"]


def download_zip(config: SimConfig) -> Path:
    """Download the LCL zip to `raw_dir/lcl/` unless it is already there; check its size."""
    path = config.raw_dir / "lcl" / config.lcl_zip_name
    if path.exists() and path.stat().st_size == config.lcl_zip_bytes:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    with requests.get(config.lcl_download_url, stream=True, timeout=config.http_timeout_s) as r:
        r.raise_for_status()
        with partial.open("wb") as f:
            for chunk in r.iter_content(chunk_size=config.download_chunk_bytes):
                f.write(chunk)
    size = partial.stat().st_size
    if size != config.lcl_zip_bytes:
        raise ValueError(f"LCL zip is {size} bytes, expected {config.lcl_zip_bytes}")
    partial.rename(path)
    return path


def read_chunks(zip_path: Path, config: SimConfig) -> Iterator[pd.DataFrame]:
    """Raw rows (all strings) from every CSV in the zip, in chunks."""
    with zipfile.ZipFile(zip_path) as zf:
        for name in sorted(n for n in zf.namelist() if n.endswith(".csv")):
            with zf.open(name) as f:
                yield from pd.read_csv(
                    f,
                    dtype=str,
                    header=0,
                    names=COLUMNS,
                    chunksize=config.lcl_csv_chunk_rows,
                )


def filter_rows(raw: pd.DataFrame, config: SimConfig) -> pd.DataFrame:
    """Keep the configured tariff group and year on the half-hour grid; parse values.

    Returns household_id, start_utc (UTC) and energy_kwh (NaN for "Null").
    """
    group = raw["tariff_group"].str.strip()
    ts = raw["timestamp"].str.strip()
    # e.g. "2013-03-31 00:30:00.0000000": keep the year, and minutes:seconds 00:00 or 30:00.
    on_grid = ts.str[14:19].isin(["00:00", "30:00"]) & ts.str[19:].str.strip(".0").eq("")
    keep = group.eq(config.lcl_tariff_group) & ts.str.startswith(f"{config.lcl_year}-") & on_grid
    rows = raw.loc[keep]
    return pd.DataFrame(
        {
            "household_id": rows["household_id"].str.strip().to_numpy(),
            "start_utc": pd.to_datetime(ts[keep].str[:19], utc=True).to_numpy(),
            "energy_kwh": pd.to_numeric(rows["energy_kwh"].str.strip(), errors="coerce").to_numpy(),
        }
    ).astype({"start_utc": "datetime64[ns, UTC]"})


def year_slots(config: SimConfig) -> pd.DatetimeIndex:
    """Every half-hour slot start (UTC) in the LCL year."""
    y = config.lcl_year
    return pd.date_range(
        f"{y}-01-01", f"{y + 1}-01-01", freq=f"{config.slot_minutes}min", tz="UTC", inclusive="left"
    )


def scan_coverage(chunks: Iterator[pd.DataFrame], config: SimConfig) -> pd.Series:
    """Share of the year's slots with a valid reading, per household."""
    counts: dict[str, int] = {}
    for raw in chunks:
        rows = filter_rows(raw, config)
        rows = rows[mark_invalid(rows["energy_kwh"], config).notna()]
        rows = rows.drop_duplicates(["household_id", "start_utc"])
        for household, n in rows.groupby("household_id").size().items():
            counts[household] = counts.get(household, 0) + int(n)
    coverage = pd.Series(counts, dtype=float) / len(year_slots(config))
    return coverage.clip(upper=1.0).sort_index()


def select_households(coverage: pd.Series, config: SimConfig) -> list[str]:
    """Seeded random choice of `lcl_households` households with coverage >= `lcl_min_coverage`."""
    eligible = sorted(coverage[coverage >= config.lcl_min_coverage].index)
    if len(eligible) < config.lcl_households:
        raise ValueError(f"Only {len(eligible)} households meet the coverage threshold")
    rng = np.random.default_rng(config.lcl_seed)
    return sorted(rng.choice(eligible, size=config.lcl_households, replace=False).tolist())


def extract_households(
    chunks: Iterator[pd.DataFrame], household_ids: list[str], config: SimConfig
) -> pd.DataFrame:
    """All filtered rows for the chosen households."""
    wanted = set(household_ids)
    parts = []
    for raw in chunks:
        rows = filter_rows(raw, config)
        parts.append(rows[rows["household_id"].isin(wanted)])
    return pd.concat(parts, ignore_index=True)


def clean_household(rows: pd.DataFrame, config: SimConfig) -> tuple[pd.Series, dict[str, float]]:
    """One household's rows -> complete half-hourly year, plus quality stats."""
    slots = year_slots(config)
    conflicts = rows.duplicated("start_utc", keep=False) & ~rows.duplicated(
        ["start_utc", "energy_kwh"], keep=False
    )
    deduped = rows.drop_duplicates("start_utc").set_index("start_utc")["energy_kwh"]
    series = mark_invalid(deduped, config).reindex(slots)

    lengths = gap_lengths(series)
    missing = int((lengths > 0).sum())
    interpolated = int(((lengths > 0) & (lengths <= config.lcl_interpolate_max_slots)).sum())
    stats = {
        "coverage": 1 - missing / len(slots),
        "slots_interpolated": interpolated,
        "slots_week_filled": missing - interpolated,
        "conflicting_duplicates": int(conflicts.sum()),
    }
    return fill_gaps(series, config).rename("energy_kwh"), stats


def build_subset(zip_path: Path, config: SimConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Coverage scan, household selection, extraction and cleaning."""
    coverage = scan_coverage(read_chunks(zip_path, config), config)
    chosen = select_households(coverage, config)
    raw = extract_households(read_chunks(zip_path, config), chosen, config)

    series, stats = [], []
    for household, rows in raw.groupby("household_id"):
        clean, quality = clean_household(rows, config)
        if quality["coverage"] < config.lcl_min_coverage:
            raise ValueError(f"{household}: coverage {quality['coverage']:.3f} after dedupe")
        series.append(clean.rename_axis("start_utc").reset_index().assign(household_id=household))
        stats.append({"household_id": household, **quality})

    consumption = pd.concat(series, ignore_index=True)[["household_id", "start_utc", "energy_kwh"]]
    households = pd.DataFrame(stats)
    households.attrs["eligible_households"] = int((coverage >= config.lcl_min_coverage).sum())
    households.attrs["std_households_in_year"] = len(coverage)
    return consumption, households


def processed_paths(config: SimConfig) -> tuple[Path, Path]:
    """Paths of the consumption and household-quality parquet files."""
    base = config.processed_dir / f"lcl_{config.lcl_year}"
    return base.with_suffix(".parquet"), Path(f"{base}_households.parquet")


def load_consumption(config: SimConfig) -> pd.DataFrame:
    """The processed consumption subset (run `make data` first)."""
    path = processed_paths(config)[0]
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run `make data` first (see README)")
    return pd.read_parquet(path)


def main() -> None:
    """CLI: download (if needed), build the subset (if needed), print a summary."""
    config = SimConfig()
    consumption_path, households_path = processed_paths(config)
    if not consumption_path.exists():
        zip_path = download_zip(config)
        consumption, households = build_subset(zip_path, config)
        consumption_path.parent.mkdir(parents=True, exist_ok=True)
        consumption.to_parquet(consumption_path, index=False)
        households.to_parquet(households_path, index=False)
        print(
            f"{households.attrs['eligible_households']} of "
            f"{households.attrs['std_households_in_year']} {config.lcl_tariff_group} households "
            f"meet {config.lcl_min_coverage:.0%} coverage in {config.lcl_year}"
        )
    consumption = pd.read_parquet(consumption_path)
    households = pd.read_parquet(households_path)
    print(
        f"{consumption_path}: {consumption['household_id'].nunique()} households, "
        f"{len(consumption)} rows"
    )
    print(households.drop(columns="household_id").describe().round(4).to_string())


if __name__ == "__main__":
    main()
