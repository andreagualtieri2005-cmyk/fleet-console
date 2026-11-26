"""Octopus price client, tested against saved real API responses (no live calls)."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from conftest import FIXTURES, FakeOctopus

from engine.config import SimConfig
from engine.data.octopus import (
    Product,
    discover_products,
    get_agile_prices,
    get_prices,
    is_home_agile,
    list_products,
    product_for_slot,
)

FAR_FUTURE = datetime(2100, 1, 1, tzinfo=UTC)


@pytest.fixture
def config(tmp_path: Path) -> SimConfig:
    return SimConfig(cache_dir=tmp_path / "cache")


def fixture_rates(product: str) -> dict[datetime, dict]:
    raw = json.loads((FIXTURES / "octopus" / f"rates_{product}.json").read_text())
    return {datetime.fromisoformat(r["valid_from"]).astimezone(UTC): r for r in raw}


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


# --- products ---


def test_list_products_follows_pagination(fake_octopus: FakeOctopus, config: SimConfig) -> None:
    small_pages = replace(config, octopus_page_size=2)
    products = list_products(utc(2025, 4, 15, 12), fake_octopus, small_pages)
    assert {p.code for p in products} >= {"AGILE-24-10-01", "AGILE-OUTGOING-19-05-13"}
    assert "AGILE-24-04-03" not in {p.code for p in products}  # no longer on sale
    assert len(fake_octopus.calls) > 1


def test_is_home_agile_filters_business_direction_and_non_agile(config: SimConfig) -> None:
    def product(code: str, direction: str) -> Product:
        return Product(code, direction, utc(2024, 1, 1), None)

    assert is_home_agile(product("AGILE-24-10-01", "IMPORT"), "IMPORT", config)
    assert is_home_agile(product("AGILE-OUTGOING-19-05-13", "EXPORT"), "EXPORT", config)
    assert not is_home_agile(product("AGILE-BB-24-10-01", "IMPORT"), "IMPORT", config)
    assert not is_home_agile(product("AGILE-OUTGOING-19-05-13", "EXPORT"), "IMPORT", config)
    assert not is_home_agile(product("COOP-PP-VAR-20-04-01", "IMPORT"), "IMPORT", config)


def test_product_for_slot_prefers_newest_and_raises_when_none() -> None:
    old = Product("AGILE-OLD", "IMPORT", utc(2023, 1, 1), None)
    new = Product("AGILE-NEW", "IMPORT", utc(2024, 1, 1), None)
    assert product_for_slot(utc(2024, 6, 1), [old, new]) is new
    assert product_for_slot(utc(2023, 6, 1), [old, new]) is old
    with pytest.raises(ValueError):
        product_for_slot(utc(2022, 6, 1), [old, new])


def test_discovery_samples_when_old_product_closes(config: SimConfig) -> None:
    # Range within one month: the ends see only A and C. B (10-15 Jun) is found only by
    # sampling at the moment A stops being on sale.
    a = {
        "code": "AGILE-A",
        "direction": "IMPORT",
        "available_from": "2024-01-01T00:00:00Z",
        "available_to": "2024-06-10T00:00:00Z",
    }
    b = {**a, "code": "AGILE-B", "available_from": "2024-06-10T00:00:00Z"}
    b["available_to"] = "2024-06-15T00:00:00Z"
    c = {**a, "code": "AGILE-C", "available_from": "2024-06-15T00:00:00Z", "available_to": None}
    fake = FakeOctopus([a, b, c], {})
    found = discover_products(utc(2024, 6, 5), utc(2024, 6, 20), "IMPORT", fake, config)
    assert {p.code for p in found} == {"AGILE-A", "AGILE-B", "AGILE-C"}


# --- prices ---


def test_normal_day_import_and_export(fake_octopus: FakeOctopus, config: SimConfig) -> None:
    prices = get_prices(date(2025, 4, 1), date(2025, 4, 1), config, fake_octopus, FAR_FUTURE)
    assert len(prices) == 48
    assert list(prices.columns) == ["import_price_p_per_kwh", "export_price_p_per_kwh"]
    assert prices.index[0] == utc(2025, 3, 31, 23)  # local midnight BST
    slot = utc(2025, 4, 1, 12)
    imp = fixture_rates("AGILE-24-10-01")[slot]
    exp = fixture_rates("AGILE-OUTGOING-19-05-13")[slot]
    assert prices.loc[slot, "import_price_p_per_kwh"] == imp["value_inc_vat"]
    assert prices.loc[slot, "export_price_p_per_kwh"] == exp["value_inc_vat"]
    assert imp["value_inc_vat"] > imp["value_exc_vat"]  # import includes VAT


def test_clock_change_day_has_46_slots(fake_octopus: FakeOctopus, config: SimConfig) -> None:
    prices = get_agile_prices(
        date(2025, 3, 30), date(2025, 3, 30), "IMPORT", config, fake_octopus, FAR_FUTURE
    )
    assert len(prices) == 46
    assert prices.index.is_unique and prices.index.is_monotonic_increasing


def test_stitches_across_product_versions(fake_octopus: FakeOctopus, config: SimConfig) -> None:
    prices = get_agile_prices(
        date(2024, 9, 30), date(2024, 10, 1), "IMPORT", config, fake_octopus, FAR_FUTURE
    )
    assert len(prices) == 96
    switch = utc(2024, 9, 30, 23)  # 1 Oct 2024 00:00 BST
    old, new = fixture_rates("AGILE-24-04-03"), fixture_rates("AGILE-24-10-01")
    for slot, value in prices.items():
        source = old if slot < switch else new
        assert value == source[slot]["value_inc_vat"]


def test_complete_month_is_cached(fake_octopus: FakeOctopus, config: SimConfig) -> None:
    day = date(2025, 4, 1)
    first = get_agile_prices(day, day, "IMPORT", config, fake_octopus, FAR_FUTURE)
    assert (config.cache_dir / "octopus" / "E-1R-AGILE-24-10-01-C" / "2025-04.json").exists()

    second_fake = FakeOctopus.from_fixtures()
    second = get_agile_prices(day, day, "IMPORT", config, second_fake, FAR_FUTURE)
    assert second_fake.rate_calls() == []
    assert second.equals(first)


def test_incomplete_month_is_not_cached(fake_octopus: FakeOctopus, config: SimConfig) -> None:
    day = date(2025, 4, 1)
    get_agile_prices(day, day, "IMPORT", config, fake_octopus, now=utc(2025, 4, 2))
    assert not (config.cache_dir / "octopus" / "E-1R-AGILE-24-10-01-C" / "2025-04.json").exists()


def test_missing_slot_raises(fake_octopus: FakeOctopus, config: SimConfig) -> None:
    rates = fake_octopus.rates_by_product["AGILE-24-10-01"]
    fake_octopus.rates_by_product["AGILE-24-10-01"] = rates[1:]
    with pytest.raises(ValueError, match="without a price"):
        get_agile_prices(
            date(2025, 4, 1), date(2025, 4, 1), "IMPORT", config, fake_octopus, FAR_FUTURE
        )


def test_duplicate_slot_raises(fake_octopus: FakeOctopus, config: SimConfig) -> None:
    rates = fake_octopus.rates_by_product["AGILE-24-10-01"]
    fake_octopus.rates_by_product["AGILE-24-10-01"] = rates + rates[:1]
    with pytest.raises(ValueError, match="duplicate"):
        get_agile_prices(
            date(2025, 4, 1), date(2025, 4, 1), "IMPORT", config, fake_octopus, FAR_FUTURE
        )
