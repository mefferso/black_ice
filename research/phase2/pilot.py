"""Inspect one immutable MADIS archive hour without downloading a cohort."""
import gzip
import hashlib
import json
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
import sys

from scipy.io import netcdf_file

EXPECTED = "8bdcea1b36238d1ab0421457e41ea412b165b51f22b02645af2517934f17f9a9"


def text(data):
    return b"".join(data).decode("ascii").strip(" \x00")


def main(path):
    raw = Path(path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != EXPECTED:
        raise ValueError(f"Archive hash changed: {digest}; retain and review the new source separately")
    with netcdf_file(BytesIO(gzip.decompress(raw)), mmap=False) as data:
        variables = data.variables
        matches = [i for i in range(variables["stationId"].shape[0])
                   if text(variables["stationId"][i]) == "ITDE7"
                   and text(variables["dataProvider"][i]) == "ITD"
                   and float(variables["observationTime"][i]) == 1737417600]
        if len(matches) != 1:
            raise ValueError(f"Expected one ITD/ITDE7 observation, found {len(matches)}")
        i = matches[0]
        value = float(variables["roadTemperature1"][i])
        if not 150 <= value <= 350:
            raise ValueError("Direct road temperature is missing or outside plausibility bounds")
        sample = {
            "archive_sha256": digest,
            "provider": text(variables["dataProvider"][i]),
            "station_id": text(variables["stationId"][i]),
            "sensor_channel": "roadTemperature1",
            "latitude": float(variables["latitude"][i]),
            "longitude": float(variables["longitude"][i]),
            "observation_time_utc": datetime.fromtimestamp(float(variables["observationTime"][i]), timezone.utc).isoformat(),
            "report_time_utc": datetime.fromtimestamp(float(variables["reportTime"][i]), timezone.utc).isoformat(),
            "received_time_utc": datetime.fromtimestamp(float(variables["receivedTime"][i]), timezone.utc).isoformat(),
            "modified_time_utc": datetime.fromtimestamp(float(variables["modifyTime"][i]), timezone.utc).isoformat(),
            "road_temperature_k": round(value, 2),
            "road_state_code": int(variables["roadState1"][i]),
            "temperature_cdd": text(variables["roadTemperature1CDD"][i:i+1]),
            "temperature_cqca": int(variables["roadTemperature1CQCA"][i]),
            "temperature_cqcr": int(variables["roadTemperature1CQCR"][i]),
            "state_cdd": text(variables["roadState1CDD"][i:i+1]),
            "state_cqca": int(variables["roadState1CQCA"][i]),
            "state_cqcr": int(variables["roadState1CQCR"][i]),
            "mounting_class": "unknown",
            "treatment": "unknown",
            "qc_interpretation": "unassessed",
        }
    print(json.dumps(sample, indent=2, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
