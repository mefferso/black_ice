"""Check the main Pages forecast and request a recovery run when eligible."""
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from urllib.request import urlopen

from blackice.forecast import HORIZON, ICING_SCOPE, MODEL_VERSION, SCHEMA, validate
from blackice.sources import HOUR, LOCATIONS, utc


def recovery_reason(now, generated, runs):
    if generated is not None and timedelta() <= now - generated < 2 * HOUR:
        return "fresh"
    if any(run["status"] != "completed" for run in runs):
        return "forecast in flight"
    if runs and now - utc(runs[0]["createdAt"]) < timedelta(minutes=45):
        return "retry cooldown"
    return "dispatch"


def publication_time(document, now):
    """Check the live schema and axes, including prior valid schema-2 deployments."""
    generated = utc(document["generated_at"])
    start = generated.replace(minute=0, second=0, microsecond=0)
    points = document["points"]
    if (generated > now or document["schema"] != SCHEMA or document["icing_scope"] != ICING_SCOPE
            or document["research_guidance"] is not True
            or document["readiness"]["status"] not in ("review_coverage", "degraded", "abstain")
            or not isinstance(document["readiness"]["reasons"], list)
            or [point["code"] for point in points] != [loc["code"] for loc in LOCATIONS]):
        raise ValueError("Invalid live publication")
    if document.get("model_version") == MODEL_VERSION:
        validate(document)
        return generated
    for point in points:
        if (len(point["hours"]) != HORIZON or not isinstance(point["antecedent"], list)
                or not isinstance(point["completeness"]["forecast"], list)
                or not all(isinstance(point["episodes"][key], list) for key in ("bridge", "road"))):
            raise ValueError("Invalid live forecast structure")
        for lead, row in enumerate(point["hours"]):
            when = start + lead * HOUR
            if (utc(row["interval_start"]) != when or utc(row["state_time"]) != when + HOUR
                    or not all(isinstance(row[key], dict) and "index" in row[key]
                               and isinstance(row[key].get("flags"), list)
                               and isinstance(row[key].get("drivers"), list) for key in ("bridge", "road"))):
                raise ValueError("Invalid live forecast row")
    return generated


def read_publication(now):
    for _ in range(2):
        try:
            with urlopen("https://mefferso.github.io/black_ice/forecast.json", timeout=15) as response:
                return publication_time(json.load(response), now), "readable"
        except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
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
