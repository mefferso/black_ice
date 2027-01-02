"""Read-only forecast cadence report from successful Pages jobs on main."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import statistics
import subprocess
from urllib.request import urlopen

from blackice.cadence import PUBLICATION_INTERVAL_HOURS, RECOVERY_AFTER_HOURS, STALE_AFTER_HOURS
from blackice.sources import utc

REPOSITORY = "mefferso/black_ice"
PAGES_FORECAST = "https://mefferso.github.io/black_ice/forecast.json"


def api(path):
    return json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{REPOSITORY}/{path}"], timeout=20,
    ))


def report(now):
    cutoff = now - timedelta(hours=24)
    runs = api("actions/workflows/forecast.yml/runs?branch=main&per_page=100")["workflow_runs"]
    relevant = {"schedule", "push", "workflow_dispatch"}
    attempts = Counter()
    publications = []
    prior = None
    failures = []
    for run in runs:
        event = run["event"]
        if event not in relevant:
            continue
        recent = utc(run["created_at"]) >= cutoff
        if recent:
            attempts[event] += 1
        jobs = api(f"actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")["jobs"]
        for job in jobs:
            if recent and job["conclusion"] not in (None, "success", "skipped"):
                failures.append((job["name"], job["conclusion"], run["html_url"]))
            if job["name"] == "deploy" and job["conclusion"] == "success":
                confirmed = next((step["completed_at"] for step in job["steps"]
                                  if step["name"] == "Record confirmed Pages deployment time"
                                  and step["conclusion"] == "success"), None)
                when = utc(confirmed or job["completed_at"])
                if when >= cutoff:
                    publications.append((when, event, run["html_url"]))
                elif prior is None or when > prior:
                    prior = when
        if prior is not None and not recent:
            break

    publications.sort()
    ordered = ([prior] if prior is not None else []) + [when for when, _, _ in publications]
    gaps = [(second - first).total_seconds() / 60 for first, second in zip(ordered, ordered[1:])]
    print(f"## Pages cadence from {cutoff.isoformat()} to {now.isoformat()}\n")
    print(f"- {PUBLICATION_INTERVAL_HOURS}-hour target ({24 // PUBLICATION_INTERVAL_HOURS} nominal scheduled starts per 24 hours); "
          f"new-cycle stale warning >{STALE_AFTER_HOURS} h, recovery threshold {RECOVERY_AFTER_HOURS} h.")
    print("- Trigger counts are observed starts, not matched cron slots; transition windows may include the prior schedule.")
    print(f"- Successful Pages publications in window: {len(publications)}.")
    print("- Workflow triggers: " + ", ".join(f"{key} {attempts[key]}" for key in sorted(relevant)) + ".")
    if gaps:
        print(f"- Measured gaps: {len(gaps)}, median {statistics.median(gaps):.1f} min, longest {max(gaps):.1f} min.")
    else:
        print("- Too few confirmed publications to measure a completed interval.")
    if ordered:
        print(f"- Most recent confirmed publication age: {(now - ordered[-1]).total_seconds() / 60:.1f} min.")
    else:
        print("- No confirmed publication in the sampled runs.")
    if prior is None:
        print("- No prior successful deployment found in the sample. Gaps are limited to the window.")
    try:
        with urlopen(PAGES_FORECAST, timeout=20) as response:
            forecast = json.load(response)
        generated = utc(forecast["generated_at"])
        age = (now - generated).total_seconds() / 3600
        published_threshold = forecast["stale_after_hours"]
        if type(published_threshold) not in (int, float) or not 0 < published_threshold <= 72 or age < 0:
            raise ValueError("Invalid live generation metadata")
        freshness = "stale" if age > published_threshold else "within published freshness threshold"
        recovery = "age eligible; other guards apply" if age >= RECOVERY_AFTER_HOURS else "below age threshold"
        print(f"- Live generation: {generated.isoformat()}, age {age * 60:.1f} min, "
              f"readiness {forecast['readiness']['status']}; {freshness} (published >{published_threshold} h); "
              f"recovery: {recovery}.")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"- Live generation could not be read ({type(exc).__name__}).")
    for when, event, url in publications:
        print(f"- [{when.isoformat()}]({url}) ({event}).")
    for job, conclusion, url in failures:
        print(f"- [{job}]({url}) reported {conclusion}.")
    watchdog = api("actions/workflows/publication-watchdog.yml/runs?branch=main&per_page=5")["workflow_runs"]
    if watchdog:
        latest = watchdog[0]
        print(f"- [Latest watchdog]({latest['html_url']}) at {latest['created_at']}: "
              f"{latest['conclusion'] or latest['status']}.")
    print("\nThis sample measures observed delivery. No six-hour service-level or skill claim is implied.")


if __name__ == "__main__":
    report(datetime.now(timezone.utc))
