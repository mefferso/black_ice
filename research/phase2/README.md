# Phase 2 observation pilot

This pilot verifies a single archived MADIS row and records Dom's independently retrieved six-hour Iowa sample in the [source feasibility record](../../docs/pavement-observations.md). It is a data-access and provenance exercise, with no model scoring, labels or coefficient fitting. ITDE7 is in Idaho and Iowa is out of region. Neither establishes Gulf Coast performance.

## Reproduce the MADIS row

Python 3 and SciPy are required. Fetch only this one public file and run the reader from the repository root.

```sh
curl -fL 'https://madis-data.ncep.noaa.gov/madisPublic1/data/archive/2025/01/21/LDAD/rwis/netCDF/20250121_0000.gz' -o madis-20250121-0000.gz
python research/phase2/pilot.py madis-20250121-0000.gz
```

The script checks the compressed-file SHA-256 and selects provider ITD, station ITDE7, sensor 1, observation 2025-01-21 00:00 UTC. In the retrieved file, latitude is 46.6156, longitude −114.5899, pavement temperature 264.95 K, road-state code 6, temperature CDD S, temperature CQCA 16446 and CQCR 0, state CDD C, state CQCA 2 and CQCR 0. These are raw provider fields, not an assertion of QC pass. Mounting and treatment are unknown. The script does not equate station identity with an independent sensor across different providers.

The gzip download is not committed. The source hash and selector are the reproducibility manifest. If the archive changes, the reader stops for review. The IEM six-hour URL and its independent hash are recorded in the source feasibility document. Dom subsequently independently retrieved the Iowa sample with HTTP 200 and verified the same SHA-256. The earlier HTTP 503 was this executor’s result. Dom also independently retrieved the MADIS archive with HTTP 200 and reproduced the selected row. Do not commit a bulk copy before confirming provider redistribution permissions.

For the MADIS row, observation time is 00:00:00 UTC, provider report time 00:14:07, received time 00:13:46, and modification time 00:14:08 on January 21, 2025. Observation time identifies the measured state, report time is the provider report timestamp, received time is the recorded intake timestamp, and modification time is the archive record modification. They are separate raw fields. The received timestamp precedes the report timestamp in this record, so no ordering is assumed. The row was not available at 00:00 UTC for use as a predictor.
