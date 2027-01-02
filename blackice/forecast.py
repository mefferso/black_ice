"""Build and validate an atomic 30-point, 72-hour publication."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, fields
from datetime import datetime, timezone
import hashlib
import json
import logging
from math import isclose, isfinite
from pathlib import Path
import sys

from .cadence import STALE_AFTER_HOURS
from .model import State, Settings, SURFACES, advance
from .sources import (
    HOUR, LOCATIONS, METAR_ENDPOINT, NDFD_FUTURE_TOLERANCE, THERMAL_FIELDS, atomic_json, get_grid, metar_reports, metar_station_coverage,
    ndfd_hours, observations, qpe_hours, utc,
)

HORIZON = 72
SPINUP = 22  # AviationWeather's rolling 24h history leaves a fetch margin.
SCHEMA = 2
MODEL_VERSION = "4.0-experimental.7"
ICING_SCOPE = "precipitation_only"
SETTINGS = Settings()
SIGNATURE = hashlib.sha256(json.dumps(
    [MODEL_VERSION, ICING_SCOPE, LOCATIONS,
     hashlib.sha256(Path(__file__).with_name("sources.py").read_bytes()).hexdigest(), asdict(SETTINGS), {key: list(value) for key, value in SURFACES.items()}],
    sort_keys=True).encode()).hexdigest()[:16]
LOG = logging.getLogger(__name__)


def episodes(rows, surface):
    """Bracket threshold crossings between modeled end-of-hour samples."""
    runs = []
    active = None
    previous_index = None
    started = False
    for row in rows:
        number = row[surface]["index"]
        start, end = row["interval_start"], row["state_time"]
        if number is not None and number > 0:
            if active is None:
                onset_status = ("bracketed" if previous_index == 0
                                else "after_gap" if started else "first_sample")
                active = dict(onset_status=onset_status, onset_by=end,
                              onset_after=start if onset_status == "bracketed" else None,
                              last_positive=end, peak_start=start, peak_end=end,
                              peak_index=number, ending_status="horizon", ending_by=None)
                runs.append(active)
            if number > active["peak_index"]:
                active.update(peak_start=start, peak_end=end, peak_index=number)
            elif number == active["peak_index"] and active["peak_end"] == start:
                active["peak_end"] = end
            active["last_positive"] = end
        elif active:
            active["ending_status"] = "gap" if number is None else "bracketed"
            if number == 0:
                active["ending_by"] = end
            active = None
        started = True
        previous_index = number
    return runs


def completeness(point):
    antecedent = point["antecedent"]
    usable = [row for row in antecedent if row["observation_usable"]]
    consecutive = 0
    for row in reversed(antecedent):
        if not row["observation_usable"]:
            break
        consecutive += 1
    def has_precipitation_evidence(row):
        amount = row["qpf_mm"]
        return amount == 0 or (amount is not None and row["phase"] is not None)

    forecast = []
    for offset in range(0, HORIZON, 24):
        hours = point["hours"][offset:offset + 24]
        forecast.append(dict(start_lead_h=offset, hours=len(hours),
                             thermal=sum(all(row[key] is not None for key in THERMAL_FIELDS) for row in hours),
                             precipitation=sum(map(has_precipitation_evidence, hours)),
                             **{surface: sum(row[surface]["index"] is not None for row in hours)
                                for surface in SURFACES}))
    uncertainty = {}
    for row in point["hours"]:
        for surface in SURFACES:
            for reason in row[surface]["uncertainty"]:
                uncertainty[reason] = uncertainty.get(reason, 0) + 1
    return dict(forecast=forecast, antecedent=dict(hours=len(antecedent), thermal=len(usable), consecutive_thermal=consecutive,
                suspect_or_incomplete=sum(row["observation_status"] == "suspect_or_incomplete" for row in antecedent),
                precipitation=sum(map(has_precipitation_evidence, antecedent)),
                freshest_usable=datetime.fromtimestamp(max(row["observation_epoch"] for row in usable),
                                                       timezone.utc).isoformat() if usable else None),
                uncertainty_surface_hours=uncertainty)


def readiness(points, unavailable_metar_stations=()):
    """Apply an availability rubric for review, independent of risk calibration."""
    near_term = {surface: sum(point["completeness"]["forecast"][0][surface] >= 12 for point in points)
                 for surface in SURFACES}
    issues = []
    if any(count < 15 for count in near_term.values()):
        status = "abstain"
        issues.append("Fewer than half of locations have 12 usable hours in the first 24 hours for at least one surface")
    else:
        status = "review_coverage"
    if any(any(window[key] < 18 for key in (*SURFACES, "thermal", "precipitation"))
           for point in points for window in point["completeness"]["forecast"]):
        issues.append("Incomplete coverage in at least one location or 24-hour forecast window")
    if any(any(point["completeness"]["antecedent"][key] < SETTINGS.initial_thermal_hours
               for key in ("consecutive_thermal", "precipitation")) for point in points):
        issues.append("Limited antecedent observations at some locations")
    if unavailable_metar_stations or any(point["ndfd_issued"] is None for point in points):
        issues.append("Source outage, truncation, or rejected issuance affects some inputs")
    if issues and status != "abstain":
        status = "degraded"
    return dict(status=status, reasons=issues, locations_with_half_near_term=near_term,
                incomplete_metar_stations=list(unavailable_metar_stations))


STATE_FIELDS = {field.name for field in fields(State)}
# A pavement point cannot store 100 metres of water equivalent. This corruption
# ceiling is deliberately far above plausible snow/ice and is not a model limit.
MAX_CHECKPOINT_WATER_MM = 100_000


def valid_interpolation(metadata, when, source):
    if not isinstance(metadata, dict) or metadata.get("source") != source:
        return False
    try:
        effective = metadata["effective"]
        return (utc(metadata["interval_start"]) == when
                and utc(metadata["before"]) == when - HOUR and utc(metadata["after"]) == when + HOUR
                and isinstance(effective, dict) and bool(effective) and effective.keys() <= set(THERMAL_FIELDS)
                and all(type(value) in (int, float) and isfinite(value) for value in effective.values()))
    except (ValueError, TypeError, KeyError, OverflowError):
        return False


def valid_checkpoint(saved, state_time):
    if not isinstance(saved, dict) or saved.keys() != STATE_FIELDS:
        return False
    lineage = saved["thermal_interpolation"]
    if lineage is not None:
        try:
            when = utc(lineage["interval_start"])
            if not valid_interpolation(lineage, when, "antecedent") or when + HOUR > state_time:
                return False
        except (TypeError, ValueError, KeyError, OverflowError):
            return False
    water = [saved[key] for key in ("liquid", "snow", "refreezing", "active")]
    return (
        all(type(saved[key]) in (int, float) and -100 <= saved[key] <= 100
            for key in ("pavement", "substrate"))
        # Compare before adding; converting a corrupt JSON integer to float can overflow.
        and all(type(amount) in (int, float) and 0 <= amount <= MAX_CHECKPOINT_WATER_MM for amount in water)
        and sum(water) <= MAX_CHECKPOINT_WATER_MM
        and all(type(saved[key]) is int and saved[key] >= 0 for key in ("thermal_hours", "warm_dry_hours"))
        and saved["warm_dry_hours"] <= saved["thermal_hours"]
        and all(type(saved[key]) is bool for key in ("moisture_uncertain", "thermal_gap"))
        and not (saved["warm_dry_hours"] > 0 and (saved["pavement"] <= 5 or sum(water) >= 0.001))
        and not (saved["warm_dry_hours"] >= 8 and (saved["moisture_uncertain"] or (
            saved["thermal_gap"] and saved["thermal_hours"] >= SETTINGS.initial_thermal_hours
        )))
    )


def fill_single_thermal_gaps(rows, hours=None, source=None):
    """Interpolate one bracketed hour within a single forcing series."""
    complete = [all(row[key] is not None for key in THERMAL_FIELDS) for row in rows]
    for i, row in enumerate(rows):
        if 0 < i < len(rows) - 1 and not complete[i] and complete[i - 1] and complete[i + 1]:
            fills = {key: (rows[i - 1][key] + rows[i + 1][key]) / 2
                     for key in THERMAL_FIELDS if row[key] is None}
            filled = dict(row, **fills, flags=[*row["flags"], "Isolated thermal gap interpolated"])
            if filled["dew_c"] <= filled["air_c"] + 2:
                if hours is not None:
                    filled["thermal_interpolation"] = dict(
                        source=source, interval_start=hours[i].isoformat(),
                        before=hours[i - 1].isoformat(), after=hours[i + 1].isoformat(), effective=fills,
                    )
                yield filled
                continue
        yield row


def point_forecast(loc, observed_hours, forecast_hours, actual, future, previous, grid_url, issued):
    states = {}
    checkpoints = {}
    previous = previous if isinstance(previous, dict) else {}
    previous_time = observed_hours[0].isoformat()
    snapshot = previous.get(previous_time)
    for surface in SURFACES:
        saved = snapshot.get(surface) if isinstance(snapshot, dict) else None
        if saved is not None and not valid_checkpoint(saved, observed_hours[0]):
            LOG.warning("observation_checkpoint_invalid point=%s surface=%s", loc["code"], surface)
            saved = None
        states[surface] = State(**saved) if saved is not None else None
    checkpoints[previous_time] = {name: asdict(state) if state else None for name, state in states.items()}
    modeled_observations = list(fill_single_thermal_gaps(actual, observed_hours, "antecedent"))
    for when, forcing in zip(observed_hours, modeled_observations):
        for surface, properties in SURFACES.items():
            states[surface], _ = advance(states[surface], forcing, when, loc, properties, SETTINGS)
        checkpoints[(when + HOUR).isoformat()] = {
            key: asdict(value) if value else None for key, value in states.items()
        }
    rows = []
    for when, source, forcing in zip(forecast_hours, future, fill_single_thermal_gaps(future, forecast_hours, "forecast")):
        row = dict(interval_start=when.isoformat(), state_time=(when + HOUR).isoformat(), **source)
        if forcing.get("thermal_interpolation"):
            row["thermal_interpolation"] = forcing["thermal_interpolation"]
        for surface, properties in SURFACES.items():
            states[surface], row[surface] = advance(states[surface], forcing, when, loc, properties, SETTINGS)
        rows.append(row)
    antecedent = []
    for when, raw, effective in zip(observed_hours, actual, modeled_observations):
        row = dict(interval_start=when.isoformat(), interval_end=(when + HOUR).isoformat(), **raw)
        if effective.get("thermal_interpolation"):
            row["thermal_interpolation"] = effective["thermal_interpolation"]
        antecedent.append(row)
    point = dict(**loc, grid_url=grid_url, ndfd_issued=issued.isoformat() if issued else None,
                 antecedent=antecedent, hours=rows,
                 episodes={surface: episodes(rows, surface) for surface in SURFACES})
    return point, checkpoints


def load_state(path):
    try:
        document = json.loads(path.read_text())
        if document["signature"] == SIGNATURE and isinstance(document["points"], dict):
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
        (reports, missing_metar), qpes = metar_future.result(), radar_future.result()
    points = []
    checkpoints = {}
    for loc, (url, properties) in zip(LOCATIONS, grid):
        issued, future = ndfd_hours(properties, hours, now)
        saved = previous.get(loc["code"], {})
        snapshot = saved.get(history[0].isoformat()) if isinstance(saved, dict) else None
        resumes = isinstance(snapshot, dict) and any(
            valid_checkpoint(snapshot.get(surface), history[0]) for surface in SURFACES
        )
        actual = list(observations(loc, history, reports, qpes, missing_metar,
                                   as_of=now, checkpoint_at_start=resumes))
        point, checkpoints[loc["code"]] = point_forecast(
            loc, history, hours, actual, future, saved, url, issued)
        point["completeness"] = completeness(point)
        points.append(point)
    return dict(schema=SCHEMA, model_version=MODEL_VERSION, configuration=SIGNATURE, icing_scope=ICING_SCOPE,
                generated_at=now.isoformat(), stale_after_hours=STALE_AFTER_HOURS,
                timezone="America/Chicago", research_guidance=True,
                units={"temperature": "degC", "wind": "m/s", "water": "mm water equivalent"},
                readiness=readiness(points, missing_metar),
                metar_station_coverage=metar_station_coverage(reports, history),
                sources={"observations": METAR_ENDPOINT, "mrms": "NOAA MRMS MultiSensor_QPE_01H",
                         "forecast": "NWS NDFD gridpoints API"}, points=points), checkpoints


FORCING_RANGES = {"air_c": (-65, 58), "dew_c": (-85, 42), "wind_ms": (0, 250 / 3.6),
                  "cloud": (0, 1), "qpf_mm": (0, 2000)}


def validate_forcing(row):
    for key, (low, high) in FORCING_RANGES.items():
        value = row[key]
        if value is not None and (type(value) not in (int, float) or not low <= value <= high):
            raise ValueError(f"Invalid forcing range for {key}")
    if row["phase"] not in (None, "none", "rain", "snow", "active"):
        raise ValueError("Unknown precipitation phase")
    if row["qpf_mm"] and row["phase"] == "none":
        raise ValueError("Positive precipitation cannot have a dry phase")
    air, dew = row["air_c"], row["dew_c"]
    if air is not None and dew is not None and dew > air + 2:
        raise ValueError("Inconsistent air and dew point temperatures")


def strings(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def validate_interpolation(row, rows, i, when, source):
    metadata = row["thermal_interpolation"]
    if not 0 < i < len(rows) - 1 or not valid_interpolation(metadata, when, source):
        raise ValueError("Invalid thermal interpolation provenance")
    reconstructed = list(fill_single_thermal_gaps(rows[i - 1:i + 2]))[1]
    effective = metadata["effective"]
    if (effective.keys() != {key for key in THERMAL_FIELDS if row[key] is None}
            or any(reconstructed[key] != value for key, value in effective.items())):
        raise ValueError("Thermal interpolation disagrees with source brackets")


def validate_budget(budget, row, value):
    water = ("initial_water_mm", "final_water_mm", "allocated_precip_mm", "liquid_runoff_mm")
    terms = (*water, "vapor_exchange_mm", "mass_residual_mm", "initial_energy_j_m2",
             "final_energy_j_m2", "external_energy_j_m2", "phase_energy_j_m2", "energy_residual_j_m2")
    if any(type(budget[key]) not in (int, float) or not isfinite(budget[key]) for key in terms):
        raise ValueError("Invalid surface budget values")
    if any(budget[key] < 0 for key in water) or budget["vapor_exchange_mm"] > 1e-10:
        raise ValueError("Invalid precipitation-only budget")
    amount, phase = row["qpf_mm"], row["phase"]
    partitioned = phase in ("rain", "snow", "active")
    expected_allocated = amount if amount is not None and partitioned else 0
    expected_unresolved = None if amount is None or (amount == 0 and partitioned) else amount - expected_allocated
    unresolved = budget["unresolved_precip_mm"]
    if not isclose(budget["allocated_precip_mm"], expected_allocated, abs_tol=1e-8) or (
        (expected_unresolved is None and unresolved is not None)
        or (expected_unresolved is not None and (
            type(unresolved) not in (int, float) or unresolved < 0
            or not isclose(unresolved, expected_unresolved, abs_tol=1e-8)
        ))
    ):
        raise ValueError("Invalid precipitation partition")
    mass = (budget["final_water_mm"] - budget["initial_water_mm"] - budget["allocated_precip_mm"]
            - budget["vapor_exchange_mm"] + budget["liquid_runoff_mm"])
    energy = (budget["final_energy_j_m2"] - budget["initial_energy_j_m2"]
              - budget["external_energy_j_m2"] - budget["phase_energy_j_m2"])
    for residual, recorded, tolerance in ((mass, budget["mass_residual_mm"], 1e-8),
                                           (energy, budget["energy_residual_j_m2"], 1e-6)):
        if abs(residual) > tolerance or abs(recorded) > tolerance or abs(residual - recorded) > tolerance:
            raise ValueError("Surface budget failed numerical closure")
    depths = [value[key] for key in ("ice_mm", "liquid_mm", "snow_swe_mm")]
    if None not in depths and abs(sum(depths) - budget["final_water_mm"]) > 0.0015 + 1e-10:
        raise ValueError("Surface depths disagree with water budget")


def validate(document, enforce_coverage=True):
    try:
        return validate_publication(document, enforce_coverage)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("Malformed publication structure") from exc


def validate_publication(document, enforce_coverage):
    if document["schema"] != SCHEMA or document["research_guidance"] is not True:
        raise ValueError("Unexpected publication schema")
    if document.get("icing_scope") != ICING_SCOPE:
        raise ValueError("Unexpected icing scope; prior vapor-inclusive forecasts cannot be republished")
    generated = utc(document["generated_at"])
    start = generated.replace(minute=0, second=0, microsecond=0)
    points = document["points"]
    if [point["code"] for point in points] != [loc["code"] for loc in LOCATIONS]:
        raise ValueError("Publication must contain all legacy locations in order")
    if not strings(document["readiness"]["reasons"]) or not strings(document["readiness"]["incomplete_metar_stations"]):
        raise ValueError("Invalid readiness reason or station lists")
    if type(document["stale_after_hours"]) not in (int, float) or not 0 < document["stale_after_hours"] <= 72:
        raise ValueError("Invalid forecast freshness threshold")
    usable = 0
    identified = 0
    for point, loc in zip(points, LOCATIONS):
        if any(point[name] != loc[name] for name in ("lat", "lon", "name")):
            raise ValueError("Invalid point metadata")
        if len(point["hours"]) != HORIZON:
            raise ValueError("Incomplete forecast horizon")
        issued = point["ndfd_issued"]
        if issued is not None and not -NDFD_FUTURE_TOLERANCE <= generated - utc(issued) <= 12 * HOUR:
            raise ValueError("Invalid forecast source issuance")
        if len(point["antecedent"]) != SPINUP:
            raise ValueError("Invalid antecedent horizon")
        for offset, observation in enumerate(point["antecedent"]):
            expected = start + (offset - SPINUP) * HOUR
            if utc(observation["interval_start"]) != expected or utc(observation["interval_end"]) != expected + HOUR:
                raise ValueError("Invalid antecedent axis")
            if type(observation["observation_usable"]) is not bool or not strings(observation["flags"]):
                raise ValueError("Invalid antecedent observation metadata")
            if observation.get("thermal_interpolation") is not None:
                validate_interpolation(observation, point["antecedent"], offset, expected, "antecedent")
            amount = observation["qpf_mm"]
            if amount is not None and (type(amount) not in (int, float) or not 0 <= amount <= 2540):
                raise ValueError("Invalid antecedent precipitation amount")
            if observation["phase"] not in (None, "none", "rain", "snow", "active"):
                raise ValueError("Invalid antecedent precipitation phase")
            product = observation.get("qpe_product")
            if product is not None and not isinstance(product, str):
                raise ValueError("Invalid antecedent precipitation source")
        thermals = 0
        for i, row in enumerate(point["hours"]):
            validate_forcing(row)
            hour = start + i * HOUR
            if utc(row["interval_start"]) != hour or utc(row["state_time"]) != hour + HOUR:
                raise ValueError("Non-hourly axis")
            if row.get("thermal_interpolation") is not None:
                validate_interpolation(row, point["hours"], i, hour, "forecast")
            for records in row.get("ndfd_intervals", {}).values():
                cursor = hour
                for record in records:
                    left, right = utc(record["start"]), utc(record["end"])
                    clipped = min(right, hour + HOUR)
                    if max(left, hour) != cursor or clipped <= cursor:
                        raise ValueError("Invalid NDFD source intervals")
                    if "fraction" in record and not isclose(record["fraction"], (clipped - cursor) / (right - left)):
                        raise ValueError("Invalid NDFD interval fraction")
                    cursor = clipped
                if cursor != hour + HOUR:
                    raise ValueError("Incomplete NDFD source intervals")
            thermals += all(row[key] is not None for key in THERMAL_FIELDS)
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
                if not all(strings(value[key]) for key in ("flags", "drivers", "uncertainty")):
                    raise ValueError("Invalid surface explanation lists")
                if value["snow_status"] not in ("unknown", "unassessed", "below_indicator"):
                    raise ValueError("Invalid surface snow status")
                if index is None and not value["flags"]:
                    raise ValueError("Unknown risk requires an explanation")
                if value.get("mechanism") not in (None, "Active icing", "Residual moisture refreezing"):
                    raise ValueError("Unexpected ice mechanism")
                if (index is None) != (value["confidence"] == "Unavailable") or value["confidence"] not in (
                    "Limited", "Low", "Unavailable"
                ):
                    raise ValueError("Invalid surface confidence")
                if value["confidence"] == "Limited" and (value["flags"] or value["uncertainty"]):
                    raise ValueError("Limited confidence cannot have recorded uncertainty")
                for key in ("pavement_c", "liquid_mm", "ice_mm", "snow_swe_mm"):
                    amount = value[key]
                    if amount is not None and (type(amount) not in (int, float) or not isfinite(amount)
                                               or (key != "pavement_c" and amount < 0)):
                        raise ValueError("Invalid surface state value")
                    if amount is None and index is not None:
                        raise ValueError("Scored result requires surface state values")
                if index is not None:
                    ice = value["ice_mm"]
                    # Published depths are rounded to 0.001 mm; the index uses the full reservoir.
                    allowed = [min(100, round(100 * depth / SETTINGS.glaze_high_reference_mm))
                               for depth in (max(0, ice - 0.0005000001), ice + 0.0005000001)]
                    if not allowed[0] <= index <= allowed[1]:
                        raise ValueError("Glaze index disagrees with frozen water depth")
                budget = value["budget"]
                if budget is not None:
                    validate_budget(budget, row, value)
                elif index is not None:
                    raise ValueError("Scored surface requires a budget")
                identified += index is not None
        if point.get("episodes") != {surface: episodes(point["hours"], surface) for surface in SURFACES}:
            raise ValueError("Invalid or missing surface episodes")
        usable += bool(point["ndfd_issued"]) and thermals >= 60
        if len(point["antecedent"]) != SPINUP or point["completeness"] != completeness(point):
            raise ValueError("Invalid forecast or antecedent completeness metadata")
    if document["readiness"] != readiness(points, document["readiness"]["incomplete_metar_stations"]):
        raise ValueError("Invalid readiness metadata")
    if enforce_coverage and not any(point["ndfd_issued"] for point in points):
        raise ValueError("No usable NDFD issuance; retaining last publication")
    return usable, identified


def publish(document, checkpoints, runtime):
    # Validate before replacing the single-file publication. Browser never joins different cycles.
    coverage, identified = validate(document)
    atomic_json(runtime / "state.json", {"signature": SIGNATURE, "points": checkpoints})
    atomic_json(runtime / "forecast.json", document)
    LOG.info("publication_health %s", json.dumps(dict(
        schema=document["schema"], generated_at=document["generated_at"],
        readiness=document["readiness"]["status"], locations_with_thermal_coverage=coverage,
        scored_surface_hours=identified, incomplete_metar_stations=document["readiness"]["incomplete_metar_stations"],
        locations_with_ndfd=sum(bool(point["ndfd_issued"]) for point in document["points"]),
    ), sort_keys=True))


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
