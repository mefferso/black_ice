"""Build and validate an atomic 30-point, 72-hour publication."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import sys

from .model import State, Settings, SURFACES, advance
from .sources import (
    HOUR, LOCATIONS, METAR_URL, atomic_json, get_grid, metar_reports,
    ndfd_hours, observations, qpe_hours, utc,
)

HORIZON = 72
SPINUP = 22  # AviationWeather's rolling 24h history leaves a fetch margin.
SCHEMA = 1
MODEL_VERSION = "4.0-experimental.1"
SETTINGS = Settings()
SIGNATURE = hashlib.sha256(json.dumps(
    [MODEL_VERSION, asdict(SETTINGS), {key: list(value) for key, value in SURFACES.items()}],
    sort_keys=True).encode()).hexdigest()[:16]
LOG = logging.getLogger(__name__)


def episodes(rows, surface):
    runs = []
    active = None
    for row in rows:
        number = row[surface]["index"]
        if number is not None and number >= SETTINGS.moderate_index:
            if active is None:
                active = dict(onset=row["valid_time"], peak=row["valid_time"],
                              peak_index=number, ending=None, start_censored=row is rows[0])
                runs.append(active)
            if number > active["peak_index"]:
                active.update(peak=row["valid_time"], peak_index=number)
        elif active:
            if number is not None:
                active["ending"] = row["valid_time"]
            active = None
    return runs


def point_forecast(loc, observed_hours, forecast_hours, actual, future, previous, grid_url, issued):
    states = {}
    checkpoints = {}
    previous_time = observed_hours[0].isoformat()
    for surface in SURFACES:
        saved = previous.get(previous_time, {}).get(surface)
        states[surface] = State(**saved) if saved is not None else None
    checkpoints[previous_time] = {name: asdict(state) if state else None for name, state in states.items()}
    for when, forcing in zip(observed_hours, actual):
        for surface, properties in SURFACES.items():
            states[surface], _ = advance(states[surface], forcing, when, loc, properties, SETTINGS)
        checkpoints[(when + HOUR).isoformat()] = {
            key: asdict(value) if value else None for key, value in states.items()
        }
    rows = []
    for when, forcing in zip(forecast_hours, future):
        row = dict(valid_time=when.isoformat(), **forcing)
        for surface, properties in SURFACES.items():
            states[surface], row[surface] = advance(states[surface], forcing, when, loc, properties, SETTINGS)
        rows.append(row)
    antecedent = [dict(valid_time=when.isoformat(), **forcing) for when, forcing in zip(observed_hours, actual)]
    return dict(**loc, grid_url=grid_url, ndfd_issued=issued.isoformat() if issued else None,
                antecedent=antecedent, hours=rows,
                episodes={surface: episodes(rows, surface) for surface in SURFACES}), checkpoints


def load_state(path):
    try:
        document = json.loads(path.read_text())
        if document["signature"] == SIGNATURE:
            return document["points"]
    except (OSError, ValueError, KeyError, TypeError):
        LOG.info("observation_checkpoints_unavailable")
    return {}


def build(now, runtime):
    start = now.replace(minute=0, second=0, microsecond=0)
    history = [start - n * HOUR for n in range(SPINUP, 0, -1)]
    hours = [start + n * HOUR for n in range(HORIZON)]
    previous = load_state(runtime / "state.json")
    with ThreadPoolExecutor(max_workers=8) as pool:
        metar_future = pool.submit(metar_reports, now)
        radar_future = pool.submit(qpe_hours, [hour + HOUR for hour in history], LOCATIONS, runtime, now)
        grid = list(pool.map(lambda loc: get_grid(loc, runtime), LOCATIONS))
        reports, qpes = metar_future.result(), radar_future.result()
    points = []
    checkpoints = {}
    for loc, (url, properties) in zip(LOCATIONS, grid):
        issued, future = ndfd_hours(properties, hours, now)
        actual = list(observations(loc, history, reports, qpes))
        point, checkpoints[loc["code"]] = point_forecast(
            loc, history, hours, actual, future, previous.get(loc["code"], {}), url, issued)
        points.append(point)
    return dict(schema=SCHEMA, model_version=MODEL_VERSION, configuration=SIGNATURE,
                generated_at=now.isoformat(), stale_after_hours=3,
                timezone="America/Chicago", research_guidance=True,
                units={"temperature": "degC", "wind": "m/s", "water": "mm water equivalent"},
                sources={"observations": METAR_URL, "mrms": "NOAA MRMS MultiSensor_QPE_01H",
                         "forecast": "NWS NDFD gridpoints API"}, points=points), checkpoints


def validate(document, enforce_coverage=True):
    if document["schema"] != SCHEMA or document["research_guidance"] is not True:
        raise ValueError("Unexpected publication schema")
    generated = utc(document["generated_at"])
    start = generated.replace(minute=0, second=0, microsecond=0)
    points = document["points"]
    if [point["code"] for point in points] != [loc["code"] for loc in LOCATIONS]:
        raise ValueError("Publication must contain all legacy locations in order")
    usable = 0
    identified = 0
    for point, loc in zip(points, LOCATIONS):
        if any(point[name] != loc[name] for name in ("lat", "lon", "name")):
            raise ValueError("Invalid point metadata")
        if len(point["hours"]) != HORIZON:
            raise ValueError("Incomplete forecast horizon")
        thermals = 0
        for i, row in enumerate(point["hours"]):
            if utc(row["valid_time"]) != start + i * HOUR:
                raise ValueError("Non-hourly axis")
            thermals += all(row[key] is not None for key in ("air_c", "dew_c", "wind_ms", "cloud"))
            for surface in SURFACES:
                value = row[surface]
                index = value["index"]
                category = ("Unknown" if index is None else "High" if index >= SETTINGS.high_index
                            else "Moderate" if index >= SETTINGS.moderate_index
                            else "Low" if index else "Minimal")
                if value["category"] != category or (
                    index is not None and (type(index) is not int or not 0 <= index <= 100)
                ):
                    raise ValueError("Invalid risk index/category")
                if index is None and not value["flags"]:
                    raise ValueError("Unknown risk requires an explanation")
                identified += index is not None
        usable += bool(point["ndfd_issued"]) and thermals >= 60
    if enforce_coverage and (usable < 24 or not identified):
        raise ValueError(f"Live coverage gate failed: {usable}/30 stations with thermal forcing, {identified} scored surfaces")
    return usable, identified


def publish(document, checkpoints, runtime):
    # Validate before replacing the single-file publication. Browser never joins different cycles.
    coverage, identified = validate(document)
    atomic_json(runtime / "state.json", {"signature": SIGNATURE, "points": checkpoints})
    atomic_json(runtime / "forecast.json", document)
    LOG.info("published stations_with_thermal_coverage=%s scored_surfaces=%s", coverage, identified)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "runtime")
    try:
        document, checkpoints = build(datetime.now(timezone.utc), target)
        publish(document, checkpoints, target)
    except (ValueError, OSError) as exc:
        LOG.error("publication_rejected error=%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
