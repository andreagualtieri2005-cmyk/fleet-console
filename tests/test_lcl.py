"""LCL loader on a small synthetic zip in the real file format (no download)."""

import zipfile
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from engine.config import SimConfig
from engine.data.lcl import (
    build_subset,
    download_zip,
    filter_rows,
    load_consumption,
    read_chunks,
    scan_coverage,
    select_households,
    year_slots,
)

HEADER = "LCLid,stdorToU,DateTime,KWH/hh (per half hour) \n"


def config_for(tmp_path: Path) -> SimConfig:
    return SimConfig(
        raw_dir=tmp_path / "raw",
        processed_dir=tmp_path / "processed",
        lcl_households=2,
        lcl_csv_chunk_rows=5_000,  # force many chunks
    )


def lines(household: str, group: str, stamps: pd.DatetimeIndex, value: str = "0.25") -> list[str]:
    return [f"{household},{group},{t:%Y-%m-%d %H:%M:%S}.0000000, {value} \n" for t in stamps]


@pytest.fixture
def lcl_zip(tmp_path: Path) -> Path:
    """Four households in the LCL format, split over two CSV files."""
    slots = year_slots(SimConfig())
    good = lines("MAC_A", "Std", slots)
    good[100] = good[100].replace(" 0.25 ", " Null ")  # missing reading
    good[200] = good[200].replace(" 0.25 ", " -1.0 ")  # meter error
    good.insert(300, good[300])  # exact duplicate
    good.insert(0, "MAC_A,Std,2012-12-31 23:30:00.0000000, 0.25 \n")  # previous year
    good.insert(5, "MAC_A,Std,2013-01-01 02:13:40.0000000, 0.25 \n")  # off the grid
    half_year = lines("MAC_B", "Std", slots[: len(slots) // 2])  # coverage 0.5
    tou = lines("MAC_C", "ToU", slots)  # other tariff group
    straddle = lines("MAC_D", "Std", slots, value="0.5")  # split across files

    path = tmp_path / "raw" / "lcl" / "lcl.zip"
    path.parent.mkdir(parents=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        half = len(straddle) // 2
        zf.writestr(
            "Small LCL Data/part_0.csv", HEADER + "".join(good + half_year + straddle[:half])
        )
        zf.writestr("Small LCL Data/part_1.csv", HEADER + "".join(straddle[half:] + tou))
    return path


def test_filter_rows_parses_and_filters() -> None:
    raw = pd.DataFrame(
        {
            "household_id": [" MAC1", "MAC1", "MAC1", "MAC1", "MAC2"],
            "tariff_group": ["Std", "Std ", "Std", "Std", "ToU"],
            "timestamp": [
                "2013-03-31 00:30:00.0000000",
                "2013-03-31 01:00:00.0000000",
                "2013-03-31 01:13:40.0000000",  # off grid
                "2014-01-01 00:00:00.0000000",  # other year
                "2013-03-31 00:30:00.0000000",  # ToU
            ],
            "energy_kwh": [" 0.5 ", " Null ", "0.1", "0.1", "0.1"],
        }
    )
    out = filter_rows(raw, SimConfig())
    assert out["household_id"].tolist() == ["MAC1", "MAC1"]
    assert out["start_utc"].iloc[0] == pd.Timestamp("2013-03-31 00:30", tz="UTC")
    assert out["energy_kwh"].iloc[0] == 0.5
    assert pd.isna(out["energy_kwh"].iloc[1])


def test_coverage_and_selection(lcl_zip: Path, tmp_path: Path) -> None:
    config = config_for(tmp_path)
    coverage = scan_coverage(read_chunks(lcl_zip, config), config)
    assert set(coverage.index) == {"MAC_A", "MAC_B", "MAC_D"}  # no ToU
    assert coverage["MAC_D"] == 1.0
    assert coverage["MAC_A"] == pytest.approx(1 - 2 / len(year_slots(config)))
    assert coverage["MAC_B"] == pytest.approx(0.5)
    assert select_households(coverage, config) == ["MAC_A", "MAC_D"]
    with pytest.raises(ValueError):
        select_households(coverage, replace(config, lcl_households=3))


def test_selection_is_seeded() -> None:
    coverage = pd.Series(1.0, index=[f"MAC{i:03d}" for i in range(50)])
    config = replace(SimConfig(), lcl_households=10)
    first = select_households(coverage, config)
    assert first == select_households(coverage, config)
    assert first != select_households(coverage, replace(config, lcl_seed=7))


def test_build_subset_gives_complete_clean_years(lcl_zip: Path, tmp_path: Path) -> None:
    config = config_for(tmp_path)
    consumption, households = build_subset(lcl_zip, config)
    n_slots = len(year_slots(config))
    assert consumption.groupby("household_id").size().to_dict() == {
        "MAC_A": n_slots,
        "MAC_D": n_slots,
    }
    assert consumption["energy_kwh"].notna().all()
    assert (consumption["energy_kwh"] >= 0).all()
    a = consumption[consumption["household_id"] == "MAC_A"].set_index("start_utc")["energy_kwh"]
    assert (a == 0.25).all()  # the Null and the -1.0 were interpolated from neighbours
    quality = households.set_index("household_id")
    assert quality.loc["MAC_A", "slots_interpolated"] == 2
    assert quality.loc["MAC_D", "coverage"] == 1.0


def test_download_skipped_when_zip_present(tmp_path: Path) -> None:
    config = config_for(tmp_path)
    path = config.raw_dir / "lcl" / config.lcl_zip_name
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x" * 10)
    # Wrong URL: any network call would fail, so success means no download happened.
    config = replace(config, lcl_zip_bytes=10, lcl_download_url="http://invalid.invalid/")
    assert download_zip(config) == path


def test_missing_processed_data_says_what_to_do(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make data"):
        load_consumption(config_for(tmp_path))
