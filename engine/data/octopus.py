"""Octopus Energy public API: Agile import and Agile Outgoing export prices.

Prices for a local date range come back as one half-hourly series in p/kWh (import incl. VAT;
export has no VAT, so `value_inc_vat` equals `value_exc_vat`). Agile product versions change over
time: for each slot we use the home Agile product on sale at that moment, and stitch versions
together. Raw unit-rate responses are cached per tariff and month once the month is complete.

Run `python -m engine.data.octopus [--start YYYY-MM-DD] [--end YYYY-MM-DD]` to fill the cache.
"""

import argparse
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import requests

from engine.clock import slots_utc
from engine.config import SimConfig

Direction = Literal["IMPORT", "EXPORT"]
# (url, params) -> decoded JSON. params is None when following a pagination `next` URL.
GetJson = Callable[[str, dict[str, Any] | None], dict[str, Any]]

PRICE_COLUMNS = {"IMPORT": "import_price_p_per_kwh", "EXPORT": "export_price_p_per_kwh"}


@dataclass(frozen=True)
class Product:
    """An Octopus product and the window in which it was on sale."""

    code: str
    direction: str
    available_from: datetime
    available_to: datetime | None

    def on_sale_at(self, moment: datetime) -> bool:
        """True if the product was on sale at `moment`."""
        return self.available_from <= moment and (
            self.available_to is None or moment < self.available_to
        )


def make_http_get_json(config: SimConfig) -> GetJson:
    """Real HTTP getter (the only function here that touches the network)."""
    session = requests.Session()

    def get_json(url: str, params: dict[str, Any] | None) -> dict[str, Any]:
        response = session.get(url, params=params, timeout=config.http_timeout_s)
        response.raise_for_status()
        return response.json()

    return get_json


def _parse_time(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value).astimezone(UTC)


def _get_all_results(url: str, params: dict[str, Any], get_json: GetJson) -> list[dict[str, Any]]:
    """Fetch every page of a paginated Octopus endpoint."""
    page = get_json(url, params)
    results = list(page["results"])
    while page.get("next"):
        page = get_json(page["next"], None)
        results.extend(page["results"])
    return results


def list_products(at: datetime, get_json: GetJson, config: SimConfig) -> list[Product]:
    """All products on sale at `at`."""
    raw = _get_all_results(
        f"{config.octopus_base_url}/products/",
        {"available_at": at.isoformat(), "page_size": config.octopus_page_size},
        get_json,
    )
    return [
        Product(
            code=p["code"],
            direction=p["direction"],
            available_from=_parse_time(p["available_from"]),
            available_to=_parse_time(p["available_to"]),
        )
        for p in raw
    ]


def is_home_agile(product: Product, direction: Direction, config: SimConfig) -> bool:
    """True for a home (non-business) Agile product in `direction`."""
    return (
        product.direction == direction
        and product.code.startswith(config.octopus_agile_prefix)
        and config.octopus_business_marker not in product.code
    )


def _month_start(moment: datetime) -> datetime:
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _next_month(month_start: datetime) -> datetime:
    return (month_start + timedelta(days=32)).replace(day=1)


def discover_products(
    first: datetime, last: datetime, direction: Direction, get_json: GetJson, config: SimConfig
) -> list[Product]:
    """Home Agile products on sale at any time in [first, last].

    Samples the product list at both ends, at every month start in between, and at the moment any
    discovered product stops being on sale (to catch its successor).
    """
    pending = {first, last}
    month = _next_month(_month_start(first))
    while month <= last:
        pending.add(month)
        month = _next_month(month)

    found: dict[str, Product] = {}
    sampled: set[datetime] = set()
    while pending:
        moment = pending.pop()
        sampled.add(moment)
        for product in list_products(moment, get_json, config):
            if not is_home_agile(product, direction, config) or product.code in found:
                continue
            found[product.code] = product
            end = product.available_to
            if end is not None and first < end <= last and end not in sampled:
                pending.add(end)
    return list(found.values())


def product_for_slot(slot: datetime, products: Iterable[Product]) -> Product:
    """The product on sale at `slot`; the newest one if several overlap."""
    live = [p for p in products if p.on_sale_at(slot)]
    if not live:
        raise ValueError(f"No Agile product on sale at {slot.isoformat()}")
    return max(live, key=lambda p: p.available_from)


def tariff_code(product_code: str, config: SimConfig) -> str:
    """Single-register electricity tariff code for the configured region."""
    return f"E-1R-{product_code}-{config.octopus_region}"


def fetch_unit_rates_month(
    product_code: str,
    month_start: datetime,
    get_json: GetJson,
    config: SimConfig,
    now: datetime,
) -> list[dict[str, Any]]:
    """Raw unit rates for one product and UTC month; cached once the month is complete."""
    tariff = tariff_code(product_code, config)
    cache_path = config.cache_dir / "octopus" / tariff / f"{month_start:%Y-%m}.json"
    if cache_path.exists():
        return json.loads(cache_path.read_text())

    month_end = _next_month(month_start)
    results = _get_all_results(
        f"{config.octopus_base_url}/products/{product_code}"
        f"/electricity-tariffs/{tariff}/standard-unit-rates/",
        {
            "period_from": month_start.isoformat(),
            "period_to": month_end.isoformat(),
            "page_size": config.octopus_page_size,
        },
        get_json,
    )
    if month_end <= now:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(results))
    return results


def _rates_by_slot(
    results: Iterable[dict[str, Any]], product_code: str, config: SimConfig
) -> dict[datetime, float]:
    """Map slot start -> price, checking slot length and duplicates."""
    slot_length = timedelta(minutes=config.slot_minutes)
    rates: dict[datetime, float] = {}
    for r in results:
        start = _parse_time(r["valid_from"])
        if _parse_time(r["valid_to"]) - start != slot_length:
            raise ValueError(f"{product_code}: rate at {r['valid_from']} is not one slot long")
        if start in rates:
            raise ValueError(f"{product_code}: duplicate rate at {r['valid_from']}")
        rates[start] = float(r["value_inc_vat"])
    return rates


def get_agile_prices(
    start: date,
    end: date,
    direction: Direction,
    config: SimConfig,
    get_json: GetJson,
    now: datetime | None = None,
) -> pd.Series:
    """Half-hourly Agile prices (p/kWh) for local dates `start` to `end` inclusive.

    Index: slot start (UTC). Raises ValueError if any slot has no price.
    """
    now = now or datetime.now(UTC)
    slots = slots_utc(start, end, config)
    products = discover_products(slots[0], slots[-1], direction, get_json, config)

    slots_by_product: dict[str, list[datetime]] = {}
    for slot in slots:
        slots_by_product.setdefault(product_for_slot(slot, products).code, []).append(slot)

    prices: dict[datetime, float] = {}
    for code, product_slots in slots_by_product.items():
        months = sorted({_month_start(s) for s in product_slots})
        rates: dict[datetime, float] = {}
        for month in months:
            rates |= _rates_by_slot(
                fetch_unit_rates_month(code, month, get_json, config, now), code, config
            )
        missing = [s for s in product_slots if s not in rates]
        if missing:
            raise ValueError(
                f"{code}: {len(missing)} slots without a price, first {missing[0].isoformat()}"
            )
        prices |= {s: rates[s] for s in product_slots}

    index = pd.DatetimeIndex(slots, name="start_utc")
    return pd.Series([prices[s] for s in slots], index=index, name=PRICE_COLUMNS[direction])


def get_prices(
    start: date,
    end: date,
    config: SimConfig,
    get_json: GetJson,
    now: datetime | None = None,
) -> pd.DataFrame:
    """Import and export prices side by side for local dates `start` to `end` inclusive."""
    return pd.concat(
        [get_agile_prices(start, end, d, config, get_json, now) for d in ("IMPORT", "EXPORT")],
        axis=1,
    )


def main(argv: list[str] | None = None) -> None:
    """CLI: fetch prices for a date range into the cache and print a summary."""
    config = SimConfig()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--start", type=date.fromisoformat, default=config.warmup_start_date)
    parser.add_argument("--end", type=date.fromisoformat, default=config.sim_end_date)
    args = parser.parse_args(argv)

    prices = get_prices(args.start, args.end, config, make_http_get_json(config))
    cache = Path(config.cache_dir) / "octopus"
    print(f"{len(prices)} slots, {args.start} to {args.end}; cache in {cache}/")
    print(prices.describe().round(2).to_string())


if __name__ == "__main__":
    main()
