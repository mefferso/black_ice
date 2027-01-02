"""Check the main Pages forecast and request a recovery run when eligible."""
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from math import isfinite
from urllib.request import urlopen

from blackice.cadence import RECOVERY_AFTER_HOURS, RETRY_COOLDOWN_MINUTES, STALE_AFTER_HOURS
from blackice.forecast import HORIZON, ICING_SCOPE, MODEL_VERSION, SCHEMA, episodes, strings, validate
from blackice.sources import HOUR, LOCATIONS, utc


def recovery_reason(now, generated, runs):
    if generated is not None and timedelta() <= now - generated < RECOVERY_AFTER_HOURS * HOUR:
        # A visible stale warning precedes recovery eligibility. Do not call
        # genuinely stale guidance fresh merely because the retry grace remains.
        return "fresh" if now - generated <= STALE_AFTER_HOURS * HOUR else "stale; recovery grace"
    if any(run["status"] != "completed" for run in runs):
        return "forecast in flight"
    if runs and now - utc(runs[0]["createdAt"]) < timedelta(minutes=RETRY_COOLDOWN_MINUTES):
        return "retry cooldown"
    return "dispatch"


SURFACES = ("bridge", "road")


def display_number(value):
    return type(value) in (int, float) and isfinite(value)


def nullable_number(value):
    return value is None or display_number(value)


def nullable_time(value):
    if value is None:
        return True
    try:
        utc(value)
    except (ValueError, TypeError):
        return False
    return True


def display_surface(value):
    index = value["index"]
    return (
        (index is None or (type(index) is int and 0 <= index <= 100))
        and strings(value["flags"]) and strings(value["drivers"])
        and value["confidence"] in ("Unavailable", "Low", "Limited")
        and value["snow_status"] in ("unknown", "unassessed", "below_indicator")
        and all(nullable_number(value[key]) for key in ("pavement_c", "liquid_mm", "ice_mm", "snow_swe_mm"))
    )


def validate_display(point, start):
    """Match the viewer's display contract without requiring newer scientific budget fields."""
    coverage = point["completeness"]
    antecedent = coverage["antecedent"]
    windows = coverage["forecast"]
    if (not isinstance(point["name"], str)
            or not display_number(point["lat"]) or abs(point["lat"]) > 90
            or not display_number(point["lon"]) or abs(point["lon"]) > 180
            or not nullable_time(point["ndfd_issued"])
            or not isinstance(point["antecedent"], list)
            or not all(nullable_number(row["qpf_mm"]) and (
                row.get("qpe_product") is None or isinstance(row["qpe_product"], str)
            ) for row in point["antecedent"])
            or not nullable_time(antecedent["freshest_usable"])
            or not all(type(antecedent[key]) is int for key in ("thermal", "hours", "precipitation"))
            or not isinstance(windows, list) or len(windows) != 3
            or not all(type(window[key]) is int for window in windows for key in ("start_lead_h", "hours", *SURFACES))):
        raise ValueError("Invalid live forecast display metadata")
    rows = point["hours"]
    if not isinstance(rows, list) or len(rows) != HORIZON:
        raise ValueError("Invalid live forecast horizon")
    for lead, row in enumerate(rows):
        when = start + lead * HOUR
        if (utc(row["interval_start"]) != when or utc(row["state_time"]) != when + HOUR
                or not all(nullable_number(row[key]) for key in ("air_c", "dew_c", "qpf_mm"))
                or not all(display_surface(row[surface]) for surface in SURFACES)):
            raise ValueError("Invalid live forecast row")
    for surface in SURFACES:
        actual = point["episodes"][surface]
        expected = episodes(rows, surface)
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError("Invalid live forecast episodes")
        for window, run in zip(actual, expected):
            keys = ["onset_status", "ending_status", "onset_by", "last_positive"]
            if run["onset_status"] == "bracketed":
                keys.append("onset_after")
            if run["ending_status"] == "bracketed":
                keys.append("ending_by")
            if any(window[key] != run[key] for key in keys):
                raise ValueError("Invalid live forecast episode bounds")


def publication_time(document, now):
    """Check the live schema and axes, including prior valid schema-2 deployments."""
    generated = utc(document["generated_at"])
    start = generated.replace(minute=0, second=0, microsecond=0)
    points = document["points"]
    if (generated > now or document["schema"] != SCHEMA or document["icing_scope"] != ICING_SCOPE
            or document["research_guidance"] is not True
            or document["readiness"]["status"] not in ("review_coverage", "degraded", "abstain")
            or not strings(document["readiness"]["reasons"])
            or not display_number(document["stale_after_hours"]) or document["stale_after_hours"] <= 0
            or [point["code"] for point in points] != [loc["code"] for loc in LOCATIONS]):
        raise ValueError("Invalid live publication")
    for point in points:
        validate_display(point, start)
    if document.get("model_version") == MODEL_VERSION:
        validate(document)
    return generated


def read_publication(now):
    for _ in range(2):
        try:
            with urlopen("https://mefferso.github.io/black_ice/forecast.json", timeout=15) as response:
                return publication_time(json.load(response), now), "readable"
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as error:
            status = type(error).__name__
    return None, status


def main():
    now = datetime.now(timezone.utc)
    generated, health = read_publication(now)
    runs = json.loads(subprocess.check_output([
        "gh", "run", "list", "--workflow", "forecast.yml", "--branch", "main",
        "--limit", "30", "--json", "status,createdAt,event",
    ], timeout=30))
    runs = sorted((run for run in runs if run["event"] != "pull_request"),
                  key=lambda run: run["createdAt"], reverse=True)
    decision = recovery_reason(now, generated, runs)
    publication = f"generated {generated.isoformat()}, age {now - generated}" if generated else f"unavailable ({health})"
    summary = f"Forecast {publication}, decision {decision}"
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as report:
            print(summary, file=report)
    if decision == "dispatch":
        subprocess.run(["gh", "workflow", "run", "forecast.yml", "--ref", "main"], check=True, timeout=30)


if __name__ == "__main__":
    main()
