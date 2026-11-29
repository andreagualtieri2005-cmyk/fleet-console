"""Seeded fleet generator."""

from dataclasses import replace

import pytest

from engine.config import SimConfig
from engine.fleet import fleet_frame, generate_fleet

CONFIG = SimConfig()
HOUSEHOLDS = [f"MAC{i:06d}" for i in range(200)]


def test_same_seed_same_fleet_and_new_seed_new_fleet() -> None:
    assert generate_fleet(HOUSEHOLDS, CONFIG) == generate_fleet(HOUSEHOLDS, CONFIG)
    assert generate_fleet(HOUSEHOLDS, CONFIG) != generate_fleet(
        HOUSEHOLDS, replace(CONFIG, fleet_seed=7)
    )
    # Household order in the input must not matter.
    assert generate_fleet(HOUSEHOLDS[::-1], CONFIG) == generate_fleet(HOUSEHOLDS, CONFIG)


def test_sizes_within_configured_ranges() -> None:
    fleet = generate_fleet(HOUSEHOLDS, replace(CONFIG, fleet_homes=200))
    frame = fleet_frame(fleet)
    assert frame["household_id"].is_unique and frame["home_id"].is_unique
    assert frame["battery_capacity_kwh"].between(5.0, 13.5).all()
    assert frame["battery_power_kw"].between(2.5, 5.0).all()
    with_solar = frame.loc[frame["solar_kwp"] > 0, "solar_kwp"]
    assert with_solar.between(3.0, 5.0).all()
    assert 0.4 < len(with_solar) / len(frame) < 0.6  # solar_share 0.5
    assert fleet[0].home_id == "H001"


def test_solar_share_extremes() -> None:
    assert all(
        h.solar_kwp == 0 for h in generate_fleet(HOUSEHOLDS, replace(CONFIG, solar_share=0.0))
    )
    assert all(
        h.solar_kwp > 0 for h in generate_fleet(HOUSEHOLDS, replace(CONFIG, solar_share=1.0))
    )


def test_invalid_size_raises() -> None:
    with pytest.raises(ValueError):
        generate_fleet(HOUSEHOLDS, replace(CONFIG, fleet_homes=201))
    with pytest.raises(ValueError):
        generate_fleet(HOUSEHOLDS, replace(CONFIG, fleet_homes=0))
