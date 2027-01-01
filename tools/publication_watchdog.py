"""Check the main Pages forecast and request a recovery run when eligible."""
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from urllib.request import urlopen


def recovery_reason(now, generated, runs):
    if now - generated < timedelta(hours=2):
        return "fresh"
    if any(run["status"] != "completed" for run in runs):
        return "forecast in flight"
    if runs and now - datetime.fromisoformat(runs[0]["createdAt"]) < timedelta(minutes=45):
        return "retry cooldown"
    return "dispatch"


def main():
    now = datetime.now(timezone.utc)
    with urlopen("https://mefferso.github.io/black_ice/forecast.json", timeout=30) as response:
        forecast = json.load(response)
    generated = datetime.fromisoformat(forecast["generated_at"])
    runs = json.loads(subprocess.check_output([
        "gh", "run", "list", "--workflow", "forecast.yml", "--branch", "main",
        "--limit", "30", "--json", "status,createdAt,event",
    ]))
    runs = sorted((run for run in runs if run["event"] != "pull_request"),
                  key=lambda run: run["createdAt"], reverse=True)
    decision = recovery_reason(now, generated, runs)
    summary = f"Forecast generated {generated.isoformat()}, age {now - generated}, decision {decision}"
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as report:
            print(summary, file=report)
    if decision == "dispatch":
        subprocess.run(["gh", "workflow", "run", "forecast.yml", "--ref", "main"], check=True)


if __name__ == "__main__":
    main()
