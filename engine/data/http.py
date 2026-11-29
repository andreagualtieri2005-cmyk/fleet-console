"""HTTP access for the data clients. Tests inject a fake `GetJson` instead."""

from collections.abc import Callable
from typing import Any

import requests

from engine.config import SimConfig

# (url, params) -> decoded JSON. params is None when following a pagination `next` URL.
GetJson = Callable[[str, dict[str, Any] | None], dict[str, Any]]


def make_http_get_json(config: SimConfig) -> GetJson:
    """Real HTTP getter (the only function in the data clients that touches the network)."""
    session = requests.Session()

    def get_json(url: str, params: dict[str, Any] | None) -> dict[str, Any]:
        response = session.get(url, params=params, timeout=config.http_timeout_s)
        response.raise_for_status()
        return response.json()

    return get_json
