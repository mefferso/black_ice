"""All tests synthetic: no production HTTP request, cloud resource or dispatch."""
import unittest
from datetime import datetime, timedelta, timezone
from tools.cloud_shadow import check_shadow, parse_runs, application

NOW = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)


def run(created, status="completed", conclusion="success"):
    return {
        "event": "workflow_dispatch", "head_branch": "main", "status": status,
        "conclusion": conclusion if status == "completed" else None,
        "created_at": created.isoformat().replace("+00:00", "Z"),
    }


class ShadowProbe(unittest.TestCase):
    def test_stale_would_dispatch_without_write(self):
        result = check_shadow(
            now=NOW,
            publication_reader=lambda now: (now - timedelta(hours=3), "readable"),
            runs_reader=lambda now, token: [{
                "status": "completed", "createdAt": (now - timedelta(hours=3)).isoformat()
            }],
        )
        self.assertEqual(result["decision"], "dispatch")
        self.assertTrue(result["would_dispatch"])

    def test_fresh_inflight_cooldown(self):
        for age, status, run_age, expected in (
            (1, "completed", 100, "fresh"),
            (3, "queued", 100, "forecast in flight"),
            (3, "completed", 20, "retry cooldown"),
        ):
            result = check_shadow(
                now=NOW,
                publication_reader=lambda now: (now - timedelta(hours=age), "readable"),
                runs_reader=lambda now, token: [{
                    "status": status,
                    "createdAt": (now - timedelta(minutes=run_age)).isoformat(),
                }],
            )
            self.assertEqual(result["decision"], expected)
            self.assertFalse(result["would_dispatch"])

    def test_fail_closed_on_invalid_publication_or_github(self):
        bad = check_shadow(
            now=NOW,
            publication_reader=lambda now: (None, "TimeoutError"),
            runs_reader=lambda now, token: self.fail("Must not query GitHub"),
        )
        self.assertFalse(bad["would_dispatch"])
        self.assertEqual(bad["decision"], "unknown")
        for reader in (
            lambda now, token: [],
            lambda now, token: (_ for _ in ()).throw(OSError("offline")),
        ):
            bad = check_shadow(
                now=NOW,
                publication_reader=lambda now: (now - timedelta(hours=3), "readable"),
                runs_reader=reader,
            )
            self.assertEqual(bad["decision"], "unknown")

    def test_github_malformed_or_truncated(self):
        for doc in (
            {},
            {"total_count": 101, "workflow_runs": [run(NOW)]},
            {"total_count": 1, "workflow_runs": [run(NOW, status="mystery")]},
            {"total_count": 1, "workflow_runs": [run(NOW, conclusion="what")]},
            {"total_count": 1, "workflow_runs": [run(NOW + timedelta(hours=2))]},
        ):
            with self.assertRaises(ValueError):
                parse_runs(doc, now=NOW)

    def test_valid_statuses(self):
        result = parse_runs({
            "total_count": 2,
            "workflow_runs": [
                run(NOW - timedelta(minutes=5), "in_progress"),
                run(NOW - timedelta(hours=3)),
            ],
        }, now=NOW)
        self.assertEqual(len(result), 2)

    def test_web_handler_disabled_by_default(self):
        import os
        previous = os.environ.pop("BLACKICE_SHADOW_ONLY", None)
        try:
            statuses = []
            application(
                {"REQUEST_METHOD": "POST", "PATH_INFO": "/check"},
                lambda status, values: statuses.append(status),
            )
            self.assertEqual(statuses[0], "503 Service Unavailable")
        finally:
            if previous is not None:
                os.environ["BLACKICE_SHADOW_ONLY"] = previous
