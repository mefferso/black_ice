"""Read-only, fail-closed external-scheduler probe for Black Ice.

Intentionally cannot dispatch workflows. Reuses production publication validation
and recovery eligibility logic; never trusts a missing/partial dependency.
"""
import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from urllib.request import Request, urlopen

from tools.publication_watchdog import read_publication, recovery_reason

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
LOG = logging.getLogger(__name__)
RUNS_URL = (
    "https://api.github.com/repos/mefferso/black_ice/actions/workflows/"
    "forecast.yml/runs?branch=main&per_page=100&created=%3E%3D{since}"
)


def parse_time(value):
    if not isinstance(value, str):
        raise ValueError("Invalid timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Naive timestamp")
    return parsed.astimezone(timezone.utc)


def parse_runs(document, *, now):
    """Validate a complete, recent GitHub run listing, or fail closed."""
    if not isinstance(document, dict) or not isinstance(document.get("workflow_runs"), list):
        raise ValueError("Malformed GitHub run history")
    records = document["workflow_runs"]
    total = document.get("total_count")
    if not isinstance(total, int) or total < 0 or total > len(records):
        raise ValueError("Incomplete GitHub workflow history")
    runs = []
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Malformed GitHub run")
        if record.get("event") == "pull_request":
            continue
        if record.get("head_branch") != "main":
            raise ValueError("Unexpected GitHub branch")
        if record.get("status") not in (
            "queued", "in_progress", "waiting", "requested", "pending", "completed"
        ):
            raise ValueError("Unknown GitHub run status")
        created = parse_time(record.get("created_at"))
        if created > now + timedelta(minutes=2):
            raise ValueError("Future-dated GitHub run")
        if record["status"] == "completed" and record.get("conclusion") not in (
            "success", "failure", "cancelled", "skipped", "timed_out",
            "action_required", "neutral", "stale"
        ):
            raise ValueError("Unknown GitHub run conclusion")
        runs.append({"status": record["status"], "createdAt": created.isoformat()})
    runs.sort(key=lambda item: item["createdAt"], reverse=True)
    return runs


def github_runs(now, token, *, open_url=urlopen):
    # The cooldown is 45 min; fetch 36h of run history. If >100 entries,
    # reject truncation rather than treating unseen runs as non-existent.
    since = (now - timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M:%SZ")
    request = Request(RUNS_URL.format(since=quote(since, safe="")), headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "black-ice-readonly-shadow/1",
        **({"Authorization": "Bearer " + token} if token else {}),
    })
    with open_url(request, timeout=12) as response:
        return parse_runs(json.load(response), now=now)


def check_shadow(*, now=None, publication_reader=read_publication,
                 runs_reader=github_runs, token=None):
    """Return structured *observation*, never a dispatch action."""
    started = time.monotonic()
    now = now or datetime.now(timezone.utc)
    result = {
        "mode": "shadow", "checked_at_utc": now.isoformat(), "decision": "unknown",
        "would_dispatch": False, "publication_status": "unknown", "run_status": "unknown",
    }
    try:
        generated, status = publication_reader(now)
        result["publication_status"] = status
        if generated is None or status != "readable":
            result["reason"] = "publication_invalid_or_unavailable"
            return result
        if generated.tzinfo is None or generated > now:
            result["reason"] = "invalid_publication_time"
            return result
        result["forecast_generated_at_utc"] = generated.isoformat()
        result["forecast_age_seconds"] = round((now - generated).total_seconds(), 2)
        runs = runs_reader(now, token)
        if not runs:
            result["reason"] = "no_verified_run_history"
            return result
        result["run_status"] = "verified"
        result["observed_runs"] = len(runs)
        result["latest_run_created_at_utc"] = runs[0]["createdAt"]
        result["in_flight_runs"] = sum(row["status"] != "completed" for row in runs)
        decision = recovery_reason(now, generated, runs)
        result["decision"] = decision
        result["would_dispatch"] = decision == "dispatch"
        if result["would_dispatch"]:
            # Stable across repeated 15-minute observations of the same
            # unchanged stale publication + latest workflow run. This is
            # an audit fingerprint, NOT a durable dispatch lock.
            candidate = generated.isoformat() + "|" + runs[0]["createdAt"]
            result["candidate_fingerprint"] = hashlib.sha256(candidate.encode()).hexdigest()[:16]
        return result
    except (ValueError, TypeError, KeyError, AttributeError, OSError,
            TimeoutError, json.JSONDecodeError) as error:
        LOG.warning("Shadow dependency failed (%s); no recovery decision emitted",
                    type(error).__name__)
        result["reason"] = "dependency_error"
        return result
    finally:
        result["duration_ms"] = round((time.monotonic() - started) * 1000, 2)


def application(environ, start_response):
    """WSGI service; private Cloud Run IAM authentication is mandatory."""
    method, path = environ.get("REQUEST_METHOD"), environ.get("PATH_INFO")
    if method != "POST" or path != "/check":
        status, body = "404 Not Found", {"error": "not_found"}
    elif os.environ.get("BLACKICE_SHADOW_ONLY") != "1":
        status, body = "503 Service Unavailable", {"error": "shadow_mode_not_enabled"}
    else:
        started_at = datetime.now(timezone.utc)
        body = check_shadow(now=started_at, token=os.environ.get("GITHUB_READONLY_TOKEN"))
        body["started_at_utc"] = started_at.isoformat()
        scheduled = environ.get("HTTP_X_CLOUDSCHEDULER_SCHEDULETIME")
        if scheduled:
            try:
                timestamp = parse_time(scheduled)
                body["scheduled_at_utc"] = timestamp.isoformat()
                body["start_delay_seconds"] = round((started_at - timestamp).total_seconds(), 2)
            except (ValueError, TypeError):
                body["schedule_timestamp_status"] = "invalid"
        else:
            body["schedule_timestamp_status"] = "not_provided"
        LOG.info("shadow_result %s", json.dumps(body, sort_keys=True))
        # A successful *check* returns 200 even if dependency state is unknown;
        # prevent Scheduler HTTP retries from creating duplicate observation calls.
        status = "200 OK"
    payload = json.dumps(body, sort_keys=True).encode("utf8")
    start_response(status, [("Content-Type", "application/json"),
                            ("Content-Length", str(len(payload)))])
    return [payload]
