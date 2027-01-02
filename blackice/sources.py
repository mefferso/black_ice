"""Observed and forecast inputs with explicit units, coverage and provenance."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import gzip
import json
import logging
from math import asin, cos, isfinite, radians, sin, sqrt
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HOUR = timedelta(hours=1)
NWS = "https://api.weather.gov"
MRMS = "https://mrms.ncep.noaa.gov/2D"
MRMS_ARCHIVE = "https://noaa-mrms-pds.s3.amazonaws.com/CONUS"
METAR_STATIONS = "KBTR,KHDC,KHUM,KMSY,KNEW,KASD,KBXA,KHZR,KMCB,KGPT,KPQL,KNBG,KREG,KL38,KAPS,KHSA"
METAR_ENDPOINT = "https://aviationweather.gov/api/data/metar"
METAR_LIMIT = 400
METAR_BATCH_SIZE = 4
THERMAL_FIELDS = ("air_c", "dew_c", "wind_ms", "cloud")
NDFD_FUTURE_TOLERANCE = timedelta(minutes=5)
DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")
LOG = logging.getLogger(__name__)


def utc(value):
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        raise ValueError("Timestamp must include a UTC offset")
    return date.astimezone(timezone.utc)


def bounded(value, low, high):
    return value if type(value) in (int, float) and isfinite(value) and low <= value <= high else None


def read_url(url):
    request = Request(url, headers={"User-Agent": os.getenv(
        "BLACKICE_USER_AGENT", "BlackIce-v4-research (github.com/mefferso/black_ice)"),
        "Accept": "application/geo+json, application/json, */*"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            retry_after = exc.headers.get("Retry-After", "")
            if retry_after.isdigit() and int(retry_after) > 30:
                raise
            time.sleep(int(retry_after) if retry_after.isdigit() else 2**attempt)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def atomic_json(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(document, allow_nan=False, separators=(",", ":")) + "\n")
    temporary.replace(path)


NDFD_GRID_URL = re.compile(r"https://api\.weather\.gov/gridpoints/[A-Z]{3}/\d+,\d+")


def get_grid(loc, runtime):
    path = runtime / "points" / f"{loc['code']}.json"
    lookup = f"{NWS}/points/{loc['lat']},{loc['lon']}"
    url = None
    try:
        if time.time() - path.stat().st_mtime < 7 * 86400:
            cached = json.loads(path.read_text())
            candidate = cached["url"]
            if cached["version"] == 1 and cached["lookup"] == lookup and NDFD_GRID_URL.fullmatch(candidate):
                url = candidate
            else:
                LOG.warning("ndfd_cache_invalid code=%s", loc["code"])
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError):
        LOG.warning("ndfd_cache_unreadable code=%s", loc["code"])

    try:
        if url is None:
            points = json.loads(read_url(lookup))
            url = points["properties"]["forecastGridData"]
            if not NDFD_GRID_URL.fullmatch(url):
                raise ValueError("Unexpected NWS grid URL")
            atomic_json(path, {"version": 1, "lookup": lookup, "url": url})
        properties = json.loads(read_url(url))["properties"]
        if not isinstance(properties, dict):
            raise ValueError("Invalid NDFD grid properties")
        return url, properties
    except (OSError, ValueError, KeyError, TypeError) as exc:
        LOG.warning("ndfd_load_failed code=%s error=%s", loc["code"], type(exc).__name__)
        return None, {}


def interval(value):
    date, duration = value.split("/")
    match = DURATION.fullmatch(duration)
    if not match:
        raise ValueError("Unsupported NWS interval")
    days, hours, minutes, seconds = (int(value or 0) for value in match.groups())
    start = utc(date)
    end = start + timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)
    if end <= start:
        raise ValueError("Empty interval")
    return start, end


def grid_series(properties, key, hours, unit=None, bounds=None, accumulation=False, provenance=None):
    field = properties.get(key) or {}
    if unit and field.get("uom") != f"wmoUnit:{unit}":
        return [None] * len(hours)
    intervals = []
    for item in field.get("values", []):
        try:
            start, end = interval(item["validTime"])
            value = bounded(item["value"], *bounds) if bounds else item["value"]
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
        entry = (start, end, value)
        if entry not in intervals:
            intervals.append(entry)
    intervals.sort(key=lambda entry: entry[:2])
    output = []
    for i, hour in enumerate(hours):
        hour_end = hour + HOUR
        selected = [entry for entry in intervals if entry[0] < hour_end and entry[1] > hour]
        cursor = hour
        total = 0
        records = []
        for start, end, value in selected:
            left, right = max(start, hour), min(end, hour_end)
            if left != cursor or value is None:
                break  # Gap, overlap, or invalid value. Never double-count shared time.
            fraction = (right - left) / (end - start)
            if accumulation:
                total += value * fraction
            records.append(dict(start=start.isoformat(), end=end.isoformat(), value=value,
                                **({"fraction": fraction} if accumulation else {})))
            cursor = right
        else:
            if cursor == hour_end and (accumulation or all(row[2] == selected[0][2] for row in selected)):
                output.append(total if accumulation else selected[0][2])
                if provenance is not None:
                    provenance[i][key] = records
                continue
        output.append(None)
    return output


NDFD_PHASE_CODES = {
    "active": {"freezing_rain", "freezing_drizzle"},
    "snow": {"snow", "snow_showers", "ice_pellets", "sleet", "snow_grains", "flurries"},
    "rain": {"rain", "rain_showers", "drizzle", "thunderstorms", "showers"},
}
# Official Gridpoint weather codes that do not specify falling precipitation.
NDFD_NONPRECIPITATION = {"", "blowing_dust", "blowing_sand", "blowing_snow", "fog",
                         "freezing_fog", "frost", "haze", "ice_fog", "smoke",
                         "volcanic_ash", "water_spouts"}
NDFD_SUPPORTED = NDFD_NONPRECIPITATION.union(*NDFD_PHASE_CODES.values())


def ndfd_weather_types(weather):
    if not isinstance(weather, list) or not weather or not all(isinstance(row, dict) for row in weather):
        return None
    return {str(row.get("weather") or "").lower().replace(" ", "_") for row in weather}


def weather_phase(weather, amount):
    types = ndfd_weather_types(weather)
    if types is None:
        return None, False
    fog = "freezing_fog" in types
    if types - NDFD_SUPPORTED:
        return None, fog  # Includes hail, ice crystals, freezing spray, and unrecognized codes.
    kinds = {phase for phase, codes in NDFD_PHASE_CODES.items() if types & codes}
    if len(kinds) == 1:
        return kinds.pop(), fog
    if kinds or amount:
        return None, fog
    return "none", fog


def ndfd_hours(properties, hours, now):
    try:
        issued = utc(properties["updateTime"])
        if not -NDFD_FUTURE_TOLERANCE <= now - issued <= 12 * HOUR:
            raise ValueError("NDFD update outside freshness window")
    except (KeyError, ValueError, TypeError, OverflowError):
        issued = None
        properties = {}
    provenance = [{} for _ in hours]
    definitions = [
        ("temperature", "degC", (-65, 58), False),
        ("dewpoint", "degC", (-85, 42), False),
        ("windSpeed", "km_h-1", (0, 250), False),
        ("skyCover", "percent", (0, 100), False),
        ("quantitativePrecipitation", "mm", (0, 2000), True),
        ("probabilityOfPrecipitation", "percent", (0, 100), False),
        ("weather", None, None, False),
        ("iceAccumulation", "mm", (0, 200), True),
        ("snowfallAmount", "mm", (0, 2500), True),
    ]
    fields = [grid_series(properties, key, hours, unit, bounds, accumulated, provenance)
              for key, unit, bounds, accumulated in definitions]
    data = []
    for air, dew, wind, cloud, qpf, pop, wx, ice, snow, intervals in zip(*fields, provenance):
        phase, fog = weather_phase(wx, qpf)
        flags = []
        if not issued:
            flags.append("NDFD unavailable or outside freshness window")
        if qpf is None:
            flags.append("NDFD QPF unavailable")
        if phase is None:
            flags.append("Precipitation phase unknown or mixed")
        unsupported = (ndfd_weather_types(wx) or set()) - NDFD_SUPPORTED
        if unsupported:
            flags.append("Unsupported NDFD weather code: " + ", ".join(sorted(unsupported)))
        if qpf:
            flags.append("NDFD QPF apportioned uniformly across source interval; exact precipitation timing unresolved")
        if ice and phase != "active":
            flags.append("NDFD ice accumulation with unresolved hourly phase")
            phase = None
        if qpf == 0 and ((ndfd_weather_types(wx) or set()) - NDFD_NONPRECIPITATION or ice or snow):
            qpf = None
            flags.append("Precipitation indicated with zero NDFD QPF")
        if dew is not None and air is not None and dew > air + 2:
            dew = None
            flags.append("Dew point failed consistency check")
        data.append(dict(air_c=air, dew_c=dew, wind_ms=wind / 3.6 if wind is not None else None,
                         cloud=cloud / 100 if cloud is not None else None, qpf_mm=qpf,
                         pop=pop, ndfd_ice_mm=ice, ndfd_snow_mm=snow, phase=phase,
                         freezing_fog=fog, ndfd_intervals=intervals, flags=flags))
    # NDFD weather grids carry long placeholder intervals whose weather value
    # is null, interleaved with resolved weather inside the same QPF source
    # interval. The QPF amount is already apportioned uniformly across that
    # interval, so when every weather-resolved hour sharing the hour's single
    # QPF interval agrees on one phase, adopt it for a placeholder hour
    # instead of leaving its amount unresolved. Placeholder means the hour's
    # own weather types are non-precipitation only, with no unsupported code
    # and no freezing fog; disagreement leaves the phase unresolved.
    weather_series = fields[6]
    for i, row in enumerate(data):
        if row["phase"] is not None or not row["qpf_mm"] or row["freezing_fog"]:
            continue
        types = ndfd_weather_types(weather_series[i]) or set()
        if types - NDFD_NONPRECIPITATION or types & set().union(*NDFD_PHASE_CODES.values()):
            continue
        records = row["ndfd_intervals"].get("quantitativePrecipitation") or []
        if len(records) != 1:
            continue
        interval_key = (records[0]["start"], records[0]["end"])
        donors = set()
        for other in data:
            if other["phase"] in ("rain", "snow", "active") and not other["freezing_fog"]:
                other_records = other["ndfd_intervals"].get("quantitativePrecipitation") or []
                if len(other_records) == 1 and \
                        (other_records[0]["start"], other_records[0]["end"]) == interval_key:
                    donors.add(other["phase"])
        if len(donors) == 1:
            row["phase"] = donors.pop()
            row["flags"].append("NDFD weather placeholder this hour; phase adopted from "
                                "resolved weather in the same QPF interval")
    return issued, data


def distance(loc, report):
    a, b = radians(loc["lat"]), radians(report["lat"])
    return 6371 * 2 * asin(sqrt(sin((b - a) / 2)**2
                                + cos(a) * cos(b) * sin(radians(loc["lon"] - report["lon"]) / 2)**2))


def metar_url(stations):
    return f"{METAR_ENDPOINT}?ids={','.join(stations)}&format=json&hours=24"


def metar_available(row, as_of):
    if row["obsTime"] > as_of.timestamp():
        return False
    receipt = row.get("receiptTime")
    if receipt is None:
        return True
    try:
        received = datetime.fromisoformat(receipt)
        # AWC receipt timestamps without an offset are UTC.
        return (received if received.tzinfo else received.replace(tzinfo=timezone.utc)) <= as_of
    except (TypeError, ValueError, OverflowError):
        return False


def metar_reports(now):
    """Four initial requests, with bounded station bisection if a response hits the cap."""
    records = []
    unavailable = set()

    def fetch(stations):
        try:
            rows = json.loads(read_url(metar_url(stations)))
            if not isinstance(rows, list):
                raise ValueError("Unexpected METAR payload")
        except (OSError, ValueError) as exc:
            LOG.warning("metar_load_failed stations=%s error=%s", ",".join(stations), type(exc).__name__)
            unavailable.update(stations)
            return
        if len(rows) >= METAR_LIMIT:
            LOG.warning("metar_response_capped stations=%s", ",".join(stations))
            if len(stations) > 1:
                split = len(stations) // 2
                fetch(stations[:split])
                fetch(stations[split:])
                return
            # Retain available reports; the site's missing hours still expose truncation.
            unavailable.update(stations)
        records.extend(row for row in rows if isinstance(row, dict) and row.get("icaoId") in stations
                       and bounded(row.get("lat"), 27, 34) is not None
                       and bounded(row.get("lon"), -95, -86) is not None
                       and bounded(row.get("obsTime"), (now - 25 * HOUR).timestamp(), now.timestamp()) is not None
                       and metar_available(row, now))

    stations = METAR_STATIONS.split(",")
    for start in range(0, len(stations), METAR_BATCH_SIZE):
        fetch(stations[start:start + METAR_BATCH_SIZE])
    LOG.info("metar records=%s stations=%s incomplete_batches=%s",
             len(records), len({row["icaoId"] for row in records}), ",".join(sorted(unavailable)) or "none")
    return deduplicate_metar(records), sorted(unavailable)


def deduplicate_metar(records):
    selected = {}
    for record in records:
        key = (record["icaoId"], record["obsTime"])
        raw = record.get("rawOb") or ""
        rank = ("COR" in raw.split(), record.get("receiptTime") or "", raw)
        if key not in selected or rank > selected[key][0]:
            selected[key] = (rank, record)
    return [record for _, record in selected.values()]


def metar_weather(raw):
    body, _, remarks = raw.partition(" RMK ")
    tokens = body.split()
    fog = "FZFG" in tokens
    kinds = set()
    unknown = "PWINO" in remarks.split()
    for token in tokens:
        match = re.fullmatch(r"[+-]?(?:(FZ|SH|TS|BL|DR))?((?:DZ|RA|SN|SG|IC|PL|GR|GS|UP)+)", token)
        if not match or match[1] in ("BL", "DR"):
            continue
        descriptor, codes = match.groups()
        for code in re.findall(r"..", codes):
            if code in ("SN", "SG"):
                kinds.add("snow")
            elif code in ("RA", "DZ"):
                kinds.add("active" if descriptor == "FZ" else "rain")
            else:
                unknown = True  # No validated accretion partition for pellets/hail/UP/ice crystals.
    return kinds, fog, unknown


def metar_phase(raw, amount):
    kinds, fog, unknown = metar_weather(raw)
    if not raw.strip() or unknown or len(kinds) > 1:
        return None, fog
    if kinds:
        return kinds.pop(), fog
    return ("none" if amount == 0 else None), fog


def metar_thermal(row):
    raw = row.get("rawOb") or ""
    body, _, remarks = raw.partition(" RMK ")
    group = re.search(r"(?<!\S)(M?\d{2})/(M?\d{2})\b", body)
    precision = re.search(r"\bT([01])(\d{3})([01])(\d{3})\b", remarks)
    decoded = [bounded(row.get(key), low, high) for key, low, high in (
        ("temp", -65, 58), ("dewp", -85, 42))]
    flags = []
    if group:
        coarse = [int(term.replace("M", "-")) for term in group.groups()]
        reference = coarse
        if precision:
            ats, air, dps, dew = precision.groups()
            reference = [int(air) / 10 * (-1 if ats == "1" else 1),
                         int(dew) / 10 * (-1 if dps == "1" else 1)]
        if (any(abs(a - b) > .61 for a, b in zip(reference, coarse)) or
                any(value is not None and abs(value - ref) > .61 for value, ref in zip(decoded, reference))):
            flags.append("METAR decoded and raw temperature/dew point disagree")
            decoded = [None, None]
        elif None not in decoded:
            decoded = reference
    if None not in decoded and decoded[1] > decoded[0] + .5:
        flags.append("METAR dew point exceeds air temperature tolerance")
        decoded = [None, None]
    cover_codes = {"CLR": 0, "SKC": 0, "NSC": 0, "NCD": 0, "FEW": 0.20,
                   "SCT": 0.42, "BKN": 0.75, "OVC": 1, "VV": 1, "OVX": 1}
    cloud = cover_codes.get(row.get("cover"))
    if cloud is None:
        entries = [cover_codes.get(layer.get("cover")) for layer in row.get("clouds") or []
                   if isinstance(layer, dict)]
        cloud = max((value for value in entries if value is not None), default=None)
    wind = bounded(row.get("wspd"), 0, 135)
    return (*decoded, wind * .514444 if wind is not None else None, cloud), flags


def metar_station_coverage(reports, hours):
    coverage = {station: {"reports": 0, "reported_hours": set(), "usable_hours": set()}
                for station in METAR_STATIONS.split(",")}
    for row in reports:
        bucket = coverage[row["icaoId"]]
        bucket["reports"] += 1
        thermal, _ = metar_thermal(row)
        for hour in hours:
            age = (hour + HOUR).timestamp() - row["obsTime"]
            if 0 <= age <= 3300:
                bucket["reported_hours"].add(hour)
                if None not in thermal:
                    bucket["usable_hours"].add(hour)
    return {station: dict(reports=value["reports"], reported_hours=len(value["reported_hours"]),
                          usable_hours=len(value["usable_hours"]), expected_hours=len(hours))
            for station, value in coverage.items()}


# Timing groups can concatenate several phases (SNE15FZRAB15) and
# reuse the same weather code for an ending time (RAB10E35).
METAR_TRANSITION = re.compile(r"((?:FZ)?(?:DZ|RA|SN|SG|IC|PL|GR|GS|UP))((?:[BE]\d{2,4})+)")
METAR_TRANSITION_TIME = re.compile(r"([BE])(\d{2}|\d{4})(?=[BE]|$)")


def metar_transitions(raw, epoch, start, end):
    reported = datetime.fromtimestamp(epoch, timezone.utc)
    events = []
    for token in raw.partition(" RMK ")[2].split():
        groups = list(METAR_TRANSITION.finditer(token))
        if not groups:
            continue
        for group in groups:
            code, times = group.groups()
            segments = METAR_TRANSITION_TIME.findall(times)
            if "".join(event + clock for event, clock in segments) != times:
                events.append(dict(code=code, event=None, time=None))
                continue
            for event, clock in segments:
                hour = int(clock[:2]) if len(clock) == 4 else reported.hour
                minute = int(clock[-2:])
                if hour >= 24 or minute >= 60:
                    events.append(dict(code=code, event=event, time=None))
                    continue
                stamp = reported.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if stamp > reported:
                    stamp -= HOUR if len(clock) == 2 else 24 * HOUR
                if start < stamp.timestamp() <= end:
                    events.append(dict(code=code, event=event, time=stamp.isoformat()))
        if "".join(group[0] for group in groups) != token:
            events.append(dict(code=groups[0][1], event=None, time=None))
    return events


def routine_metar(row):
    raw = (row.get("rawOb") or "").split()
    kind = row.get("metarType")
    if raw and raw[0] in ("METAR", "SPECI"):
        return raw[0] == "METAR"
    return kind == "METAR" or (kind is None and bool(raw) and raw[0] == row["icaoId"])


def observations(loc, hours, reports, qpes, unavailable=(), *, as_of=None, checkpoint_at_start=False):
    hours = tuple(hours)
    if not hours:
        return
    as_of = as_of if as_of is not None else max(hours) + HOUR
    replay_start = min(hours).timestamp()
    qpes = {end: qpe for end, qpe in qpes.items() if end <= as_of}
    stations = [(distance(loc, row), row, *metar_thermal(row))
                for row in reports if metar_available(row, as_of)]
    stations = [(d, row, thermal, flags) for d, row, thermal, flags in stations if d <= 40]
    previous_station = None
    used_fallbacks = []
    for hour in hours:
        end = hour + HOUR
        qpe = qpes.get(end, {})
        amount = qpe.get("points", {}).get(loc["code"])
        mark = end.timestamp()
        candidates = sorted((item for item in stations if 0 <= mark - item[1]["obsTime"] <= 3300),
                            key=lambda item: (item[0], -item[1]["obsTime"]))
        complete = next((entry for entry in candidates if None not in entry[2]), None)
        nearest = candidates[0] if candidates else None
        chosen = complete or nearest
        row = chosen[1] if chosen else {}
        thermal = chosen[2] if chosen else (None,) * 4
        raw = row.get("rawOb") or ""
        flags = list(nearest[3]) if nearest else []
        if complete and nearest[1]["icaoId"] != row["icaoId"]:
            flags.append(f"Used {row['icaoId']} because a nearer report from {nearest[1]['icaoId']} failed thermal QC")
        if not complete:
            flags.append("No usable nearby METAR for antecedent hour")
        if unavailable and not complete:
            flags.append("AWC acquisition incomplete")
        station = row.get("icaoId")
        usable_station = station if complete else None
        switched = bool(previous_station and usable_station and previous_station != usable_station)
        if switched:
            flags.append(f"Observation station changed from {previous_station} to {usable_station}")
        if usable_station:
            previous_station = usable_station

        remarks = raw.partition(" RMK ")[2]
        match = re.search(r"\bP(\d{4})\b", remarks)
        marker = qpe.get("product") if amount is not None else None
        trace = bool(match and match.group(1) == "0000")
        start, stop = hour.timestamp(), mark
        accumulation = None
        unresolved_window = False
        station_reports = [source for _, source, _, _ in stations if source["icaoId"] == station]
        if amount is None and match and not trace and chosen[0] <= 12 and mark - row["obsTime"] <= 1200:
            if routine_metar(row):
                prior = max((source["obsTime"] for source in station_reports
                             if source["obsTime"] < row["obsTime"] and routine_metar(source)), default=None)
                stop = row["obsTime"]
                unresolved_window = prior is None or not 40 * 60 <= stop - prior <= 80 * 60
                start = prior if prior is not None else stop - 3600
                reported = int(match.group(1)) * .254
                accumulation = dict(start=datetime.fromtimestamp(prior, timezone.utc).isoformat() if prior is not None else None,
                                    end=datetime.fromtimestamp(stop, timezone.utc).isoformat(), reported_mm=reported)
                overlaps_mrms = any(start < boundary.timestamp() and stop > (boundary - HOUR).timestamp()
                                    and data.get("points", {}).get(loc["code"]) is not None
                                    for boundary, data in qpes.items())
                if checkpoint_at_start and (prior is None or start < replay_start):
                    flags.append("METAR accumulation crosses saved-state replay boundary; amount excluded")
                elif overlaps_mrms or any(start < last and stop > first for first, last in used_fallbacks):
                    flags.append("METAR accumulation overlaps precipitation already represented; amount excluded")
                else:
                    amount = reported
                    marker = "METAR one-hour amount"
                    used_fallbacks.append((start, stop))
                    if unresolved_window:
                        flags.append("METAR accumulation start or duration unresolved")
                    elif (start, stop) != (hour.timestamp(), mark):
                        flags.append("Offset routine METAR accumulation used as an hourly proxy")
            else:
                flags.append("SPECI accumulation is partial; amount excluded")
        phase, fog = metar_phase(raw, amount)
        phase_evidence = []
        kinds, _, unsupported = metar_weather(raw)
        if amount is not None and station:
            for source in sorted(station_reports, key=lambda source: source["obsTime"]):
                epoch = source["obsTime"]
                if epoch <= start:
                    continue
                source_raw = source.get("rawOb") or ""
                in_window = epoch <= stop
                known, source_fog, source_unknown = metar_weather(source_raw) if in_window else (set(), False, False)
                events = metar_transitions(source_raw, epoch, start, stop)
                # Later reports can timestamp an earlier transition, but their present weather,
                # untimed remarks and trace groups describe a different reporting window.
                transitions = events if in_window else [event for event in events if event["time"] is not None]
                if not in_window and not transitions:
                    continue
                for event in transitions:
                    timed_kinds, _, timed_unknown = metar_weather(event["code"])
                    known.update(timed_kinds)
                    source_unknown |= timed_unknown or event["time"] is None
                unsupported |= source_unknown
                fog |= source_fog
                trace |= in_window and bool(re.search(r"\bP0000\b", source_raw.partition(" RMK ")[2]))
                kinds.update(known)
                phase_evidence.append(dict(time=datetime.fromtimestamp(source["obsTime"], timezone.utc).isoformat(),
                                           phases=sorted(known), freezing_fog=source_fog, transitions=transitions,
                                           timing_only=not in_window,
                                           unresolved_phase=source_unknown, raw=source_raw))
            if unsupported or len(kinds) > 1 or unresolved_window or (trace and phase not in kinds):
                phase = None
                flags.append("Same-station METAR evidence leaves the hourly accumulation "
                             "partition and transition time unresolved")
        if amount is None and phase is None and complete and not kinds and not unsupported \
                and not trace and not match and not fog:
            # The amount product is unavailable, but the selected station's
            # complete report for this hour positively reports no
            # precipitation: no present-weather kinds, no trace and no
            # accumulation group. Resolve the phase only; the amount stays
            # unavailable above and is still counted missing in coverage.
            phase = "none"
            flags.append("Precipitation amount unavailable; same-station METAR reports no precipitation this hour")
        if amount is None:
            flags.append("Antecedent precipitation unavailable")
        if phase is None:
            flags.append("Antecedent precipitation phase unresolved")
        if marker == "MultiSensor_QPE_01H_Pass1":
            flags.append("Preliminary MRMS accumulation")
        if amount == 0 and (trace or kinds or unsupported):
            amount = None
            flags.append("METAR precipitation or trace with zero MRMS amount")
            if phase == "none":
                phase = None
        yield dict(zip(THERMAL_FIELDS, thermal), qpf_mm=amount, phase=phase, freezing_fog=fog, flags=flags,
                   observation_station=station, observation_epoch=row.get("obsTime"),
                   observation_age_minutes=round((mark - row["obsTime"]) / 60, 1) if chosen else None,
                   observation_usable=bool(complete), observation_switched=switched,
                   observation_status=("usable" if complete else "suspect_or_incomplete" if nearest else "missing"),
                   observation_raw=raw or None, station_distance_km=round(chosen[0], 1) if chosen else None,
                   phase_evidence=phase_evidence, metar_accumulation=accumulation, qpe_product=marker, qpe_url=qpe.get("url") if marker and marker.startswith("MultiSensor") else None)


def mrms_url(end, product, archive=False):
    stamp = end.strftime("%Y%m%d-%H%M%S")
    name = f"MRMS_{product}_00.00_{stamp}.grib2.gz"
    if archive:
        return f"{MRMS_ARCHIVE}/{product}_00.00/{stamp[:8]}/{name}"
    return f"{MRMS}/{product}/{name}"


def mrms_points(end, locations, product, archive=False):
    from rasterio.io import MemoryFile

    url = mrms_url(end, product, archive)
    with MemoryFile(gzip.decompress(read_url(url))) as memory, memory.open() as grid:
        tags = grid.tags(1)
        if (tags.get("GRIB_ELEMENT") != product or tags.get("GRIB_UNIT") != "[mm]"
                or int(tags["GRIB_VALID_TIME"]) != int(end.timestamp()) or not grid.crs.is_geographic):
            raise ValueError("Unexpected MRMS grid metadata")
        coordinates = [(loc["lon"], loc["lat"]) for loc in locations]
        points = {}
        for loc, (lon, lat) in zip(locations, coordinates):
            if grid.bounds.left <= lon < grid.bounds.right and grid.bounds.bottom < lat <= grid.bounds.top:
                points[loc["code"]] = bounded(float(next(grid.sample([(lon, lat)]))[0]), 0, 500)
        return dict(product=product, url=url, points=points)


def qpe_hours(ends, locations, runtime, latest, archive=False):
    geometry = sorted([[point["code"], point["lat"], point["lon"]] for point in locations])
    final_product = "MultiSensor_QPE_01H_Pass2"

    def complete(result):
        points = result["points"]
        return (set(points) == {code for code, _, _ in geometry}
                and all(bounded(value, 0, 500) is not None for value in points.values()))

    def acquire(end):
        key = end.strftime("%Y%m%d%H")
        # Cache the settled Pass2, retry preliminary Pass1 on the next cycle.
        path = runtime / "qpe" / f"{key}.json"
        metadata = dict(version=1, geometry=geometry, end=end.isoformat(),
                        url=mrms_url(end, final_product, archive))
        try:
            cache = json.loads(path.read_text())
            result = cache["result"]
            if (cache["metadata"] == metadata and result["product"] == final_product
                    and result["url"] == metadata["url"] and complete(result)):
                return end, result
            LOG.warning("mrms_cache_invalid end=%s", end.isoformat())
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            LOG.warning("mrms_cache_unreadable end=%s", end.isoformat())
        passes = ("Pass2",) if archive or latest - end >= 2 * HOUR else ("Pass2", "Pass1")
        for name in passes:
            product = f"MultiSensor_QPE_01H_{name}"
            try:
                result = mrms_points(end, locations, product, archive)
                if name == "Pass2" and complete(result):
                    atomic_json(path, dict(metadata=metadata, result=result))
                elif name == "Pass2":
                    LOG.warning("mrms_partial end=%s", end.isoformat())
                return end, result
            except Exception as exc:  # Includes GRIB decoder errors and optional dependency failures.
                level = logging.INFO if isinstance(exc, HTTPError) and exc.code == 404 else logging.WARNING
                LOG.log(level, "mrms_unavailable end=%s product=%s error=%s",
                        end.isoformat(), product, type(exc).__name__)
        return end, {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(pool.map(acquire, ends))


LOCATIONS = json.loads(Path(__file__).with_name("locations.json").read_text())
