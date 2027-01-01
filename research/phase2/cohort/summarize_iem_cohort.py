"""Summarize frozen, development-only IEM pavement temperature extracts.

Raw exports are not committed while bulk redistribution terms remain unresolved.
Pass the four exact exports in the order printed by --help. The SHA gates ensure
the documented counts correspond to the reviewed source receipts.
"""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path
import statistics

SOURCES = [
    {
        "name": "jan2024",
        "sha256": "157499075a6cb2ac78e729aa337363afe8c6c648414f415aa7d1f2ba9898d124",
        "url": "https://mesonet.agron.iastate.edu/cgi-bin/request/rwis.py?network=IA_RWIS&src=atmos&stations=RAMI4%2CRCII4%2CERYI4&sts=2024-01-08T00%3A00Z&ets=2024-01-16T03%3A00Z&tz=UTC&what=txt&delim=comma&gis=true",
        "window": ("2024-01-08T22:00:00", "2024-01-13T03:00:00"),
        "candidate_sites": ("RAMI4", "RCII4", "ERYI4"),
    },
    {
        "name": "mar2024",
        "sha256": "5c212aaf972b8714dfef7fbe42ec90e9d2f0a6231df699a65fbe98bd184c9441",
        "url": "https://mesonet.agron.iastate.edu/cgi-bin/request/rwis.py?network=IA_RWIS&src=atmos&stations=RAMI4&sts=2024-03-21T10%3A00Z&ets=2024-03-25T20%3A00Z&tz=UTC&what=txt&delim=comma&gis=true",
        "window": ("2024-03-22T08:00:00", "2024-03-22T20:00:00"),
        "candidate_sites": ("RAMI4",),
    },
    {
        "name": "dec2024",
        "sha256": "e505266806694ab607e96c870f8cc3b8934d10fccd91681b16c4cc9c964e73d3",
        "url": "https://mesonet.agron.iastate.edu/cgi-bin/request/rwis.py?network=IA_RWIS&src=atmos&stations=RCII4&sts=2024-12-13T10%3A00Z&ets=2024-12-18T01%3A00Z&tz=UTC&what=txt&delim=comma&gis=true",
        "window": ("2024-12-14T08:00:00", "2024-12-15T01:00:00"),
        "candidate_sites": ("RCII4",),
    },
    {
        "name": "cold_dry_pilot",
        "sha256": "b471cb00f6e15301502ab2073513d369067525b2570b7cbc2753ee479e0d21f2",
        "url": "https://mesonet.agron.iastate.edu/cgi-bin/request/rwis.py?network=IA_RWIS&src=atmos&stations=RAMI4%2CRCII4%2CERYI4&sts=2025-01-21T00%3A00&ets=2025-01-21T06%3A00&tz=UTC&what=txt&delim=comma&gis=true",
        "window": ("2025-01-21T00:00:00", "2025-01-21T06:00:00"),
        "candidate_sites": ("RAMI4",),
    },
]


def summarize(path: Path, source: dict) -> dict:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != source["sha256"]:
        raise ValueError(f"{source['name']}: SHA-256 mismatch: {digest}")
    rows = list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
    keys = [(row["station"], row["obtime"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError(f"{source['name']}: duplicate station/observation time")
    start, end = map(datetime.fromisoformat, source["window"])
    in_window = [
        row for row in rows
        if start <= datetime.fromisoformat(row["obtime"]) < end
    ]
    stations = {}
    site_ids = sorted({row["station"] for row in rows})
    excluded_station_row_counts = {
        station: sum(row["station"] == station for row in rows)
        for station in site_ids if station not in source["candidate_sites"]
    }
    for station in sorted(set(site_ids).intersection(source["candidate_sites"])):
        site_rows = [row for row in rows if row["station"] == station]
        event_rows = [row for row in in_window if row["station"] == station]
        channels = {}
        for index in range(4):
            key = f"tfs{index}"
            def numeric(row: dict) -> bool:
                try:
                    return math.isfinite(float(row[key]))
                except (TypeError, ValueError):
                    return False

            values = [row for row in site_rows if numeric(row)]
            timestamps = sorted(datetime.fromisoformat(row["obtime"]) for row in values)
            gaps = [int((right - left).total_seconds() / 60) for left, right in zip(timestamps, timestamps[1:])]
            event_values = [row for row in event_rows if numeric(row)]
            missing = Counter(row[key] for row in site_rows if not numeric(row))
            channels[key] = {
                "guard_window_numeric_temperature_rows": len(values),
                "guard_window_missing_or_nonnumeric_categories": dict(sorted(missing.items())),
                "candidate_window_numeric_temperature_rows": len(event_values),
                "observed_gap_minutes": {
                    "count": len(gaps),
                    "median": statistics.median(gaps) if gaps else None,
                    "frequency": {str(k): v for k, v in sorted(Counter(gaps).items())},
                    "min": min(gaps) if gaps else None,
                    "max": max(gaps) if gaps else None,
                },
            }
        stations[station] = {
            "guard_window_rows": len(site_rows),
            "candidate_window_rows": len(event_rows),
            "channels": channels,
        }
    return {
        "name": source["name"],
        "url": source["url"],
        "sha256": digest,
        "retrieved_rows": len(rows),
        "candidate_sites": list(source["candidate_sites"]),
        "excluded_station_row_counts": excluded_station_row_counts,
        "station_time_duplicates": 0,
        "candidate_window_utc_start_inclusive_end_exclusive": list(source["window"]),
        "stations": stations,
        "interpretation": "Raw nonmissing sensor temperature counts only. No per-value QC, mounting continuity, treatment, or binary surface truth is inferred. Condition strings are not summarized as icing labels.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exports", nargs=4, type=Path, metavar="CSV", help="Jan 2024, Mar 2024, Dec 2024, then the existing Jan 2025 pilot export")
    args = parser.parse_args()
    print(json.dumps({
        "registry_commit": "93cb08515ee2072f68cb24f5e5a097aeff80ae91",
        "protocol_commit": "b0a6e3edf33b61bb44f36a9196dbdd046fee8e57",
        "exports": [summarize(path, source) for path, source in zip(args.exports, SOURCES)],
    }, indent=2))


if __name__ == "__main__":
    main()
