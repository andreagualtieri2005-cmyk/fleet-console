"""Print the API's OpenAPI schema (JSON), for the web app's generated TypeScript types.

    python -m api.openapi > web/openapi.json
"""

import json

from api.main import create_app
from api.settings import Settings


def main() -> None:
    """Build the app without reading any run and print its schema."""
    print(json.dumps(create_app(Settings()).openapi(), indent=2))


if __name__ == "__main__":
    main()
