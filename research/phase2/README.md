# Phase 2 observation pilot

This pilot verifies a single archived MADIS row and records Dom's independently retrieved six-hour Iowa sample in the [source feasibility record](../../docs/pavement-observations.md). It is a data-access and provenance exercise, with no model scoring, labels or coefficient fitting. ITDE7 is in Idaho and Iowa is out of region. Neither establishes Gulf Coast performance.

## Reproduce the MADIS row

Python 3 and SciPy are required. Fetch only this one public file and run the reader from the repository root.

```sh
curl -fL 'https://madis-data.ncep.noaa.gov/madisPublic1/data/archive/2025/01/21/LDAD/rwis/netCDF/20250121_0000.gz' -o madis-20250121-0000.gz
python research/phase2/pilot.py madis-20250121-0000.gz
```

The script checks the compressed-file SHA-256 and selects provider ITD, station ITDE7, sensor 1, observation 2025-01-21 00:00 UTC. In the retrieved file, latitude is 46.6156, longitude −114.5899, pavement temperature 264.95 K, road-state code 6, temperature CDD S, temperature CQCA 16446 and CQCR 0, state CDD C, state CQCA 2 and CQCR 0. These are raw provider fields, not an assertion of QC pass. Mounting and treatment are unknown. The script does not equate station identity with an independent sensor across different providers.

The gzip download is not committed. The source hash and selector are the reproducibility manifest. If the archive changes, the reader stops for review. The IEM six-hour URL and its independent hash are recorded in the source feasibility document. This executor received HTTP 503 for that URL, so the Iowa sample was not re-downloaded here. Do not commit a bulk copy before confirming provider redistribution permissions.
