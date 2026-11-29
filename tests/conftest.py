"""Shared test helpers: an in-memory fake of the Octopus API built from saved fixtures."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def _time(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value).astimezone(UTC)


class FakeOctopus:
    """Answers /products/ and standard-unit-rates requests like the real API, with pagination."""

    def __init__(self, products: list[dict], rates_by_product: dict[str, list[dict]]) -> None:
        self.products = products
        self.rates_by_product = rates_by_product
        self.calls: list[str] = []

    @classmethod
    def from_fixtures(cls) -> "FakeOctopus":
        folder = FIXTURES / "octopus"
        products = json.loads((folder / "products.json").read_text())
        rates = {
            path.stem.removeprefix("rates_"): json.loads(path.read_text())
            for path in folder.glob("rates_*.json")
        }
        return cls(products, rates)

    def rate_calls(self) -> list[str]:
        return [c for c in self.calls if "standard-unit-rates" in c]

    def __call__(self, url: str, params: dict[str, Any] | None) -> dict[str, Any]:
        parsed = urlparse(url)
        query = dict(parse_qsl(parsed.query)) if params is None else dict(params)
        path = parsed.path
        self.calls.append(path)

        if path.endswith("/products/"):
            at = _time(query["available_at"])
            items = [
                p
                for p in self.products
                if _time(p["available_from"]) <= at
                and (p["available_to"] is None or at < _time(p["available_to"]))
            ]
        elif path.endswith("/standard-unit-rates/"):
            product = path.split("/products/")[1].split("/")[0]
            lo, hi = _time(query["period_from"]), _time(query["period_to"])
            items = [
                r
                for r in self.rates_by_product.get(product, [])
                if lo <= _time(r["valid_from"]) < hi
            ]
        else:
            raise AssertionError(f"Unexpected URL {url}")

        page, size = int(query.get("page", 1)), int(query["page_size"])
        chunk = items[(page - 1) * size : page * size]
        more = page * size < len(items)
        next_url = (
            f"{parsed.scheme}://{parsed.netloc}{path}?{urlencode({**query, 'page': page + 1})}"
            if more
            else None
        )
        return {"count": len(items), "next": next_url, "results": chunk}


@pytest.fixture
def fake_octopus() -> FakeOctopus:
    return FakeOctopus.from_fixtures()


class FakeOpenMeteo:
    """Answers archive and previous-runs requests from saved hourly fixtures (UTC days)."""

    def __init__(self) -> None:
        from engine.config import SimConfig

        config = SimConfig()
        folder = FIXTURES / "open_meteo"
        self.data = {
            config.openmeteo_archive_url: (
                config.weather_actual_model,
                json.loads((folder / "archive.json").read_text()),
            ),
            config.openmeteo_previous_runs_url: (
                config.weather_forecast_model,
                json.loads((folder / "previous_runs.json").read_text()),
            ),
        }
        self.calls: list[tuple[str, str]] = []

    def __call__(self, url: str, params: dict[str, Any] | None) -> dict[str, Any]:
        model, hourly = self.data[url]
        assert params is not None and params["models"] == model
        assert params["timezone"] == "UTC"
        self.calls.append((url, params["start_date"]))
        keep = [
            i
            for i, t in enumerate(hourly["time"])
            if params["start_date"] <= t[:10] <= params["end_date"]
        ]
        out = {"time": [hourly["time"][i] for i in keep]}
        for variable in params["hourly"].split(","):
            out[variable] = [hourly[variable][i] for i in keep]
        return {"hourly": out}


@pytest.fixture
def fake_open_meteo() -> FakeOpenMeteo:
    return FakeOpenMeteo()
