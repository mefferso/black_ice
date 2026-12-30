"""Replay January 2025 with final MRMS and archived METAR, without forecast look-ahead."""
import csv
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from blackice.model import SURFACES, advance
from blackice.sources import HOUR, LOCATIONS, observations, qpe_hours, read_url

STATIONS = {"GPT": (30.412, -89.081), "PQL": (30.463, -88.532)}
BEGIN = datetime(2025, 1, 20, tzinfo=timezone.utc)
END = datetime(2025, 1, 24, tzinfo=timezone.utc)


def replay_reports():
    options = dict(data="metar", year1=2025, month1=1, day1=19,
                   year2=2025, month2=1, day2=24, format="onlycomma")
    urls = ["https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?"
            + urlencode({"station": station, **options}) for station in STATIONS]
    reports = []
    for station, url in zip(STATIONS, urls):
        cached = Path(f"runtime/{station}-metar.csv")
        if cached.exists() and cached.read_text().startswith("station,valid,metar"):
            data = cached.read_text()
        else:
            data = read_url(url).decode()
        for record in csv.DictReader(StringIO(data)):
            name = record["station"]
            raw = record["metar"]
            body = raw.partition(" RMK ")[0]
            wind = re.search(r"\b(?:\d{3}|VRB)(\d{2,3})(?:G\d{2,3})?KT\b", body)
            thermals = re.search(r"\b(M?\d{2})/(M?\d{2})\b", body)
            clouds = re.findall(r"\b(FEW|SCT|BKN|OVC|VV)\d{3}\b|\b(CLR|SKC|NSC)\b", body)
            if not (thermals and wind and clouds):
                continue
            air, dew = [int(token.replace("M", "-")) for token in thermals.groups()]
            lat, lon = STATIONS[name]
            when = datetime.fromisoformat(record["valid"]).replace(tzinfo=timezone.utc)
            reports.append(dict(icaoId="K" + name, lat=lat, lon=lon, obsTime=int(when.timestamp()),
                                temp=air, dewp=dew, wspd=int(wind[1]), rawOb=raw,
                                clouds=[{"cover": value or clear} for value, clear in clouds]))
    if not reports:
        raise ValueError("No replay METAR records")
    return urls, reports


def main():
    runtime = Path("runtime/replay")
    points = [loc for loc in LOCATIONS if loc["code"] in ("KGPT", "MS_JACK")]
    hours = [BEGIN + i * HOUR for i in range((END - BEGIN) // HOUR)]
    urls, reports = replay_reports()
    qpes = qpe_hours([hour + HOUR for hour in hours], points, runtime, END, archive=True)
    results = {}
    for loc in points:
        states = {key: None for key in SURFACES}
        rows = []
        for hour, forcing in zip(hours, observations(loc, hours, reports, qpes)):
            row = {"forcing": forcing, "hour_start": hour.isoformat()}
            for key, surface in SURFACES.items():
                states[key], row[key] = advance(states[key], forcing, hour, loc, surface)
            rows.append(row)
        results[loc["code"]] = rows
    (runtime / "results.json").write_text(json.dumps({"metar_urls": urls, "points": results}, indent=2) + "\n")


if __name__ == "__main__":
    main()
