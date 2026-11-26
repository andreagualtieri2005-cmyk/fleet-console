# data/

Datasets live here but are **never committed** (everything except this file is gitignored).
All sources are free and need no API key. `make data` will fetch and process them (built in steps 2-4).

| Source | What | Location |
|---|---|---|
| Octopus Energy public API | Agile import and Agile Outgoing export prices, half-hourly, region C (London) | `data/cache/octopus/` |
| Open-Meteo (Historical Weather + Historical Forecast APIs) | Actual and as-issued forecast irradiance and temperature, central London | `data/cache/open-meteo/` |
| Low Carbon London (London Datastore) | Half-hourly household consumption 2011-2014, standard-tariff group only | raw: `data/raw/lcl/`, processed subset: `data/processed/` |

Layout:
- `data/cache/`: raw API responses, cached so nothing is downloaded twice.
- `data/raw/`: manual or bulk downloads.
- `data/processed/`: cleaned parquet files used by the engine.

Any manual download step will be documented here once it's known (Low Carbon London may need one).
See `docs/data.md` for details.
