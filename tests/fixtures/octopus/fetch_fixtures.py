"""Regenerate the Octopus test fixtures from the live API (run by hand, never by tests).

    uv run python tests/fixtures/octopus/fetch_fixtures.py

Saves real responses, trimmed to a few local days:
- 2024-09-30 / 2024-10-01: Agile import switches from AGILE-24-04-03 to AGILE-24-10-01
- 2025-03-30: clocks go forward (46 slots), and 2025-03-31 (so 30 Mar - 1 Apr is contiguous)
- 2025-04-01: a normal day in the first simulation period
"""

import json
from datetime import date, timedelta
from pathlib import Path

import requests

from engine.clock import local_midnight_utc
from engine.config import SimConfig

HERE = Path(__file__).parent
CONFIG = SimConfig()
BASE = CONFIG.octopus_base_url

PRODUCT_SAMPLE_DATES = ["2024-09-15", "2024-10-15", "2025-04-15"]
NON_AGILE_KEEP = 2  # a few unrelated products, to exercise filtering

TARIFF_DAYS = {
    "AGILE-24-04-03": [date(2024, 9, 30)],
    "AGILE-24-10-01": [date(2024, 10, 1), date(2025, 3, 30), date(2025, 3, 31), date(2025, 4, 1)],
    "AGILE-OUTGOING-19-05-13": [
        date(2024, 9, 30),
        date(2024, 10, 1),
        date(2025, 3, 30),
        date(2025, 3, 31),
        date(2025, 4, 1),
    ],
}


def fetch_products() -> list[dict]:
    """Union of products on sale at the sample dates: all Agile plus a few others."""
    products: dict[str, dict] = {}
    others: dict[str, dict] = {}
    for d in PRODUCT_SAMPLE_DATES:
        r = requests.get(
            f"{BASE}/products/",
            params={"available_at": f"{d}T12:00:00Z", "page_size": 1500},
            timeout=30,
        )
        r.raise_for_status()
        for p in r.json()["results"]:
            keep = {k: p[k] for k in ("code", "direction", "available_from", "available_to")}
            (products if "AGILE" in p["code"] else others)[p["code"]] = keep
    return list(products.values()) + list(others.values())[:NON_AGILE_KEEP]


def fetch_rates(product: str, days: list[date]) -> list[dict]:
    """Unit rates for each local day, newest first like the API."""
    tariff = f"E-1R-{product}-{CONFIG.octopus_region}"
    results: list[dict] = []
    for d in days:
        r = requests.get(
            f"{BASE}/products/{product}/electricity-tariffs/{tariff}/standard-unit-rates/",
            params={
                "period_from": local_midnight_utc(d, CONFIG).isoformat(),
                "period_to": local_midnight_utc(d + timedelta(days=1), CONFIG).isoformat(),
                "page_size": 1500,
            },
            timeout=30,
        )
        r.raise_for_status()
        results.extend(r.json()["results"])
    return sorted(results, key=lambda x: x["valid_from"], reverse=True)


def main() -> None:
    (HERE / "products.json").write_text(json.dumps(fetch_products(), indent=1))
    for product, days in TARIFF_DAYS.items():
        path = HERE / f"rates_{product}.json"
        path.write_text(json.dumps(fetch_rates(product, days), indent=1))
        print(path.name)


if __name__ == "__main__":
    main()
