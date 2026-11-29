# data/

Datasets live here but are **never committed** (everything except this file is gitignored).
All sources are free and need no API key. `make data` fetches and processes them; no manual steps.

| Source | What | Location |
|---|---|---|
| Octopus Energy public API | Agile import and Agile Outgoing export prices, half-hourly, region C (London) | `data/cache/octopus/` |
| Open-Meteo (Historical Weather + Previous Runs APIs) | Actual (ECMWF IFS) and day-ahead forecast (ECMWF IFS 0.25°) irradiance, central London | `data/cache/open-meteo/` |
| Low Carbon London (London Datastore) | Half-hourly household consumption, standard-tariff group, 2013 | raw zip: `data/raw/lcl/`, subset: `data/processed/lcl_2013*.parquet` |

Layout:
- `data/cache/`: raw API responses, cached so nothing is downloaded twice.
- `data/raw/`: bulk downloads (the LCL zip, 796 MB).
- `data/processed/`: cleaned parquet files used by the engine.

## Low Carbon London
- Downloaded automatically from
  https://data.london.gov.uk/dataset/smartmeter-energy-use-data-in-london-households ("Partitioned LCL Data.zip").
  To download it by hand instead, save it as `data/raw/lcl/Partitioned LCL Data.zip`; the loader then skips the download.
- First build takes ~3 minutes; afterwards the parquet is reused. Delete `data/processed/lcl_2013*.parquet` to rebuild.
- Licence: CC BY 4.0. Contains data from UK Power Networks' Low Carbon London project, published on the London Datastore.

## Open-Meteo
- Weather data by Open-Meteo.com, licensed CC BY 4.0. The free API is for non-commercial use.

See `docs/data.md` for details.
