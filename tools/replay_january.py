"""Replay January 2025 with final MRMS and archived METAR, without forecast look-ahead."""
import csv
import importlib
import subprocess
import tarfile
from io import BytesIO
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from blackice.model import SURFACES, advance
from blackice.sources import HOUR, LOCATIONS, deduplicate_metar, observations, qpe_hours, read_url

STATIONS = {"GPT": (30.412, -89.081), "PQL": (30.463, -88.532),
            "BTR": (30.538, -91.147), "HDC": (30.524, -90.418), "NEW": (30.042, -90.028)}
POINT_CODES = ("KGPT", "MS_JACK", "KBTR", "KHDC", "KMSY")
AUDITED = "ce650c0bc130930716320f4e94e693fbe2642340"
BEGIN = datetime(2025, 1, 20, tzinfo=timezone.utc)
END = datetime(2025, 1, 25, tzinfo=timezone.utc)


def replay_reports():
    options = dict(data="metar", year1=2025, month1=1, year2=2025, month2=1, format="onlycomma")
    queries = []
    for station in STATIONS:
        for first, end, suffix in ((19, 24, ""), (24, 25, "-24")):
            opts = dict(station=station, **options, day1=first, day2=end)
            if station == "HDC" and first == 19:
                opts["latlon"] = "no"
            url = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?" + urlencode(opts)
            queries.append((url, Path(f"runtime/{station}{suffix}-metar.csv")))
    reports = []
    for url, cached in queries:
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
            precision = re.search(r"\bT([01])(\d{3})([01])(\d{3})\b", raw.partition(" RMK ")[2])
            if precision:
                ats, t, dps, d = precision.groups()
                air, dew = int(t) / 10 * (-1 if ats == "1" else 1), int(d) / 10 * (-1 if dps == "1" else 1)
            lat, lon = STATIONS[name]
            when = datetime.fromisoformat(record["valid"]).replace(tzinfo=timezone.utc)
            reports.append(dict(icaoId="K" + name, lat=lat, lon=lon, obsTime=int(when.timestamp()),
                                temp=air, dewp=dew, wspd=int(wind[1]), rawOb=raw,
                                clouds=[{"cover": value or clear} for value, clear in clouds]))
    if not reports:
        raise ValueError("No replay METAR records")
    return [url for url, _ in queries], deduplicate_metar(reports)


def audited_modules(runtime):
    files = ["blackice/model.py", "blackice/sources.py", "blackice/locations.json"]
    archive = subprocess.check_output(["git", "archive", AUDITED, *files])
    target = runtime / "audited"
    with tarfile.open(fileobj=BytesIO(archive)) as bundle:
        bundle.extractall(target, filter="data")
    sys_path = str(runtime.resolve())
    import sys
    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    return importlib.import_module("audited.blackice.model"), importlib.import_module("audited.blackice.sources")


def wet_freezing(forcing):
    """Coincident observed precipitation and at/below-freezing air, a binary reference."""
    air, amount = forcing["air_c"], forcing["qpf_mm"]
    if air is None or amount is None or forcing["phase"] is None:
        return None
    return air <= 0 and amount > 0


def main():
    runtime = Path("runtime/replay")
    runtime.mkdir(parents=True, exist_ok=True)
    points = [loc for loc in LOCATIONS if loc["code"] in POINT_CODES]
    hours = [BEGIN + i * HOUR for i in range((END - BEGIN) // HOUR)]
    urls, reports = replay_reports()
    # Cache sampled grids separately from the previous two-point replay.
    qpes = qpe_hours([hour + HOUR for hour in hours], points, runtime / "five-point", END, archive=True)
    original, original_sources = audited_modules(runtime)
    results = {}
    cases = {}
    for loc in points:
        states = {key: None for key in SURFACES}
        old_states = states.copy()
        rows = []
        legacy_input = []
        obs = observations(loc, hours, reports, qpes)
        original_obs = original_sources.observations(loc, hours, reports, qpes)
        for hour, forcing, old_forcing in zip(hours, obs, original_obs):
            row = {"forcing": forcing, "audited_forcing": old_forcing, "hour_start": hour.isoformat(),
                   "wet_freezing": wet_freezing(forcing), "audited": {}}
            for key, surface in SURFACES.items():
                states[key], row[key] = advance(states[key], forcing, hour, loc, surface)
                old_states[key], row["audited"][key] = original.advance(
                    old_states[key], old_forcing, hour, loc, original.SURFACES[key])
            rows.append(row)
            legacy_input.append(dict(time=hour.isoformat(), air=forcing["air_c"], dew=forcing["dew_c"],
                                     wind=forcing["wind_ms"], raw=forcing["observation_raw"]))
        results[loc["code"]] = rows
        cases[loc["code"]] = legacy_input
    legacy = json.loads(subprocess.check_output(
        ["node", "tools/replay_legacy.mjs"], input=json.dumps(cases), text=True))
    for code, rows in results.items():
        for row, score in zip(rows, legacy[code]):
            row["legacy"] = score
    (runtime / "results.json").write_text(json.dumps(
        {"metar_urls": urls, "audited_commit": AUDITED, "points": results}, indent=2) + "\n")


if __name__ == "__main__":
    main()
