# Geographic intelligence — V4.1

This is an optional extension to the tested Unslop V3 interface. It uses a local SVG choropleth, not MapLibre or third-party map tiles. The existing governorates REST response and date filters are the only analytical inputs. No new data is ingested into MongoDB, Kafka or Spark.

## Boundary acquisition

From repo root, run `python scripts/fetch_governorate_boundaries.py` (Python 3.9+). The script uses the standard library only, checks the geoBoundaries gbOpen PSE ADM2 metadata against the reviewed snapshot, checks all 16 source features and selects the 11 West Bank governorates by normalized names or ISO codes. It checks geometry type, coordinate range and closed rings, fails on unknown/duplicate/missing names, records provenance and source SHA-256, and atomically writes `frontend/public/geography/west-bank.json` only on success. These are structural checks, not an independent topology or cartographic accuracy assessment. The upstream URL and real file contents have not been downloaded in the authoring environment; run the script and inspect its mapping before committing.

Source: geoBoundaries / Open Data Watch, Palestine ADM2, represented year 2017, boundary ID PSE-ADM2-87354302. Source metadata: https://www.geoboundaries.org/api/current/gbOpen/PSE/ADM2/ ; license: https://creativecommons.org/licenses/by/4.0/. Modified by selecting West Bank features and normalizing labels, using the provider's simplified geometry. Boundaries are reference geometries, not assertions about legal status, territorial control, incident locations or camp boundaries.

## Verification

Run `npm run typecheck`, `npm run build` and start the API and frontend. The Playwright suite now includes a tenth test requiring the acquired geometry. It checks eleven shapes, selection of Tulkarm, snapshot totals, and no-data hatching after filtering to an empty range. All previous tests are retained. The new test has not been run against the live project. If acquisition fails, the overview still offers a governorate selector and figures without a map. Do not substitute fabricated shapes or silently change the expected names.
