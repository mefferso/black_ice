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
METAR_URL = f"https://aviationweather.gov/api/data/metar?ids={METAR_STATIONS}&format=json&hours=24"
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


def get_grid(loc, runtime):
    path = runtime / "points" / f"{loc['code']}.json"
    try:
        if path.exists() and time.time() - path.stat().st_mtime < 7 * 86400:
            url = json.loads(path.read_text())["url"]
        else:
            points = json.loads(read_url(f"{NWS}/points/{loc['lat']},{loc['lon']}"))
            url = points["properties"]["forecastGridData"]
            if not re.fullmatch(r"https://api\.weather\.gov/gridpoints/[A-Z]{3}/\d+,\d+", url):
                raise ValueError("Unexpected NWS grid URL")
            atomic_json(path, {"url": url})
        return url, json.loads(read_url(url))["properties"]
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


def grid_series(properties, key, hours, unit=None, bounds=None, accumulation=False):
    field = properties.get(key) or {}
    output = [None] * len(hours)
    if unit and field.get("uom") != f"wmoUnit:{unit}":
        return output
    covered = [0.0] * len(hours)
    for item in field.get("values", []):
        try:
            start, end = interval(item["validTime"])
            value = bounded(item["value"], *bounds) if bounds else item["value"]
        except (ValueError, KeyError, TypeError):
            continue
        if value is None:
            continue
        for i, hour in enumerate(hours):
            overlap = (min(end, hour + HOUR) - max(start, hour)).total_seconds()
            if overlap <= 0:
                continue
            if accumulation:
                fraction = overlap / (end - start).total_seconds()
                output[i] = (output[i] or 0) + value * fraction
                covered[i] += overlap
            elif start <= hour < end:
                output[i] = value
    if accumulation:
        return [value if seconds == 3600 else None for value, seconds in zip(output, covered)]
    return output


def weather_phase(weather, amount):
    if not isinstance(weather, list) or not weather or not all(isinstance(row, dict) for row in weather):
        return None, False
    types = {str(row.get("weather") or "").lower().replace(" ", "_") for row in weather}
    fog = "freezing_fog" in types
    kinds = set()
    if types & {"freezing_rain", "freezing_drizzle"} or fog:
        kinds.add("active")
    if types & {"snow", "snow_showers", "ice_pellets", "sleet", "snow_grains", "flurries"}:
        kinds.add("snow")
    if types & {"rain", "rain_showers", "drizzle", "thunderstorms", "showers"}:
        kinds.add("rain")
    if len(kinds) == 1:
        return kinds.pop(), fog
    if kinds or amount:
        return None, fog
    return "none", fog


def ndfd_hours(properties, hours, now):
    try:
        issued = utc(properties["updateTime"])
        if not -HOUR <= now - issued <= 12 * HOUR:
            raise ValueError("NDFD update outside freshness window")
    except (KeyError, ValueError, TypeError, OverflowError):
        issued = None
        properties = {}
    fields = [
        grid_series(properties, "temperature", hours, "degC", (-65, 58)),
        grid_series(properties, "dewpoint", hours, "degC", (-85, 42)),
        grid_series(properties, "windSpeed", hours, "km_h-1", (0, 250)),
        grid_series(properties, "skyCover", hours, "percent", (0, 100)),
        grid_series(properties, "quantitativePrecipitation", hours, "mm", (0, 2000), True),
        grid_series(properties, "probabilityOfPrecipitation", hours, "percent", (0, 100)),
        grid_series(properties, "weather", hours),
        grid_series(properties, "iceAccumulation", hours, "mm", (0, 200), True),
        grid_series(properties, "snowfallAmount", hours, "mm", (0, 2500), True),
    ]
    data = []
    for air, dew, wind, cloud, qpf, pop, wx, ice, snow in zip(*fields):
        phase, fog = weather_phase(wx, qpf)
        flags = []
        if not issued:
            flags.append("NDFD unavailable or outside freshness window")
        if qpf is None:
            flags.append("NDFD QPF unavailable")
        if phase is None:
            flags.append("Precipitation phase unknown or mixed")
        if qpf:
            flags.append("NDFD QPF apportioned uniformly across source interval")
        if ice and phase != "active":
            flags.append("NDFD ice accumulation with unresolved hourly phase")
            phase = None
        if dew is not None and air is not None and dew > air + 2:
            dew = None
            flags.append("Dew point failed consistency check")
        data.append(dict(air_c=air, dew_c=dew, wind_ms=wind / 3.6 if wind is not None else None,
                         cloud=cloud / 100 if cloud is not None else None, qpf_mm=qpf,
                         pop=pop, ndfd_ice_mm=ice, ndfd_snow_mm=snow, phase=phase,
                         freezing_fog=fog, flags=flags))
    return issued, data


def distance(loc, report):
    a, b = radians(loc["lat"]), radians(report["lat"])
    return 6371 * 2 * asin(sqrt(sin((b - a) / 2)**2
                                + cos(a) * cos(b) * sin(radians(loc["lon"] - report["lon"]) / 2)**2))


def metar_reports(now):
    try:
        records = json.loads(read_url(METAR_URL))
        return [row for row in records if bounded(row.get("lat"), 27, 34) is not None
                and bounded(row.get("lon"), -95, -86) is not None
                and bounded(row.get("obsTime"), (now - 25 * HOUR).timestamp(), now.timestamp() + 300)]
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        LOG.warning("metar_load_failed error=%s", type(exc).__name__)
        return []


def metar_phase(raw, amount):
    body = raw.split(" RMK ", 1)[0].split()
    if any(re.fullmatch(r"[+-]?(?:FZRA|FZDZ)(?:RA|DZ)?", token) for token in body) or "FZFG" in body:
        return "active", "FZFG" in body
    snow = any(re.fullmatch(r"[+-]?(?:SH)?(?:SN|SG|PL)(?:SN|SG|PL)?", token) for token in body)
    rain = any(re.fullmatch(r"[+-]?(?:SH|TS)?(?:RA|DZ)(?:RA|DZ)?", token) for token in body)
    if snow and rain:
        return None, False
    if snow or rain:
        return ("snow" if snow else "rain"), False
    return ("none" if amount == 0 else None), False


def observations(loc, hours, reports, qpes):
    stations = [(distance(loc, row), row) for row in reports]
    stations = [(d, row) for d, row in stations if d <= 40]
    for hour in hours:
        qpe = qpes.get(hour + HOUR, {})
        amount = qpe.get("points", {}).get(loc["code"])
        reports_near_end = [(d, row) for d, row in stations
                            if 0 <= (hour + HOUR).timestamp() - row["obsTime"] <= 3300]
        closest = min(reports_near_end, key=lambda pair: (pair[0], -pair[1]["obsTime"]), default=None)
        row = closest[1] if closest else {}
        raw = row.get("rawOb") or ""
        # Prrrr is the report's one-hour amount in hundredths of an inch.
        match = re.search(r"\bP(\d{4})\b", raw.partition(" RMK ")[2])
        flags = []
        maker = qpe.get("product") if amount is not None else None
        if amount is None and match and closest[0] <= 12:
            # Report time may precede hour end. Keep this fallback strictly local.
            if 0 <= (hour + HOUR).timestamp() - row["obsTime"] <= 1200:
                amount = int(match.group(1)) * 0.254 or None  # P0000 may be trace
                maker = "METAR one-hour amount" if amount is not None else None
        if amount is None:
            flags.append("Antecedent precipitation unavailable")
        if maker == "MultiSensor_QPE_01H_Pass1":
            flags.append("Preliminary MRMS accumulation")
        phase, fog = metar_phase(raw, amount)
        if amount == 0 and phase in ("rain", "snow"):
            amount = None
            flags.append("METAR precipitation with zero MRMS amount")
        cover_codes = {"CLR": 0, "SKC": 0, "NSC": 0, "NCD": 0, "FEW": 0.20,
                       "SCT": 0.42, "BKN": 0.75, "OVC": 1, "VV": 1}
        cloud = cover_codes.get(row.get("cover"))
        if cloud is None and row.get("clouds"):
            entries = [cover_codes.get(layer["cover"]) for layer in row["clouds"]]
            cloud = max((value for value in entries if value is not None), default=None)
        wind = bounded(row.get("wspd"), 0, 135)
        yield dict(air_c=bounded(row.get("temp"), -65, 58), dew_c=bounded(row.get("dewp"), -85, 42),
                   cloud=cloud, wind_ms=wind * 0.514444 if wind is not None else None,
                   qpf_mm=amount, phase=phase, freezing_fog=fog, flags=flags,
                   observation_station=row.get("icaoId"), observation_epoch=row.get("obsTime"),
                   station_distance_km=round(closest[0], 1) if closest else None, qpe_product=maker,
                   qpe_url=qpe.get("url") if maker and maker.startswith("MultiSensor") else None)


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
    def acquire(end):
        key = end.strftime("%Y%m%d%H")
        # Cache the settled Pass2, retry preliminary Pass1 on the next cycle.
        path = runtime / "qpe" / f"{key}.json"
        if path.exists():
            return end, json.loads(path.read_text())
        passes = ("Pass2",) if archive or latest - end >= 2 * HOUR else ("Pass2", "Pass1")
        for name in passes:
            product = f"MultiSensor_QPE_01H_{name}"
            try:
                result = mrms_points(end, locations, product, archive)
                if name == "Pass2":
                    atomic_json(path, result)
                return end, result
            except Exception as exc:  # Includes GRIB decoder errors and optional dependency failures.
                level = logging.INFO if isinstance(exc, HTTPError) and exc.code == 404 else logging.WARNING
                LOG.log(level, "mrms_unavailable end=%s product=%s error=%s",
                        end.isoformat(), product, type(exc).__name__)
        return end, {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(pool.map(acquire, ends))


LOCATIONS = json.loads(Path(__file__).with_name("locations.json").read_text())
