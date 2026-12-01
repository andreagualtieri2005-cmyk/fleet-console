"""Print the API's OpenAPI schema (JSON), for the web app's generated TypeScript types.

python -m api.openapi > web/openapi.json

Also includes the static export's own shapes (`StaticIndex`, `ScenarioRun`), which no endpoint
returns but the web app reads from `index.json`.
"""

import json
from typing import Any

from pydantic.json_schema import models_json_schema

from api.main import create_app
from api.models import ScenarioRun, StaticIndex
from api.settings import Settings

EXPORT_MODELS = [StaticIndex, ScenarioRun]


def schema() -> dict[str, Any]:
    """The app's schema (built without reading any run) plus the export models."""
    spec = create_app(Settings()).openapi()
    _, extra = models_json_schema(
        [(m, "serialization") for m in EXPORT_MODELS],
        ref_template="#/components/schemas/{model}",
    )
    components = spec.setdefault("components", {}).setdefault("schemas", {})
    for name, definition in extra.get("$defs", {}).items():
        components.setdefault(name, definition)
    return spec


def main() -> None:
    """Print the schema."""
    print(json.dumps(schema(), indent=2))


if __name__ == "__main__":
    main()
