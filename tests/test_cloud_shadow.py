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

    def test_candidate_fingerprint_is_stable_without_new_run(self):
        def evaluate(at):
            return check_shadow(
                now=at,
                publication_reader=lambda now: (NOW - timedelta(hours=5), "readable"),
                runs_reader=lambda now, token: [{
                    "status": "completed",
                    "createdAt": (NOW - timedelta(hours=4)).isoformat(),
                }],
            )
        first = evaluate(NOW)
        later = evaluate(NOW + timedelta(minutes=15))
        self.assertTrue(first["would_dispatch"])
        self.assertEqual(first["candidate_fingerprint"], later["candidate_fingerprint"])
        self.assertEqual(len(first["candidate_fingerprint"]), 16)

    def test_http_unknown_dependency_returns_200_without_retry_pressure(self):
        import os
        from unittest.mock import patch
        statuses = []
        env = {"REQUEST_METHOD": "POST", "PATH_INFO": "/check",
               "HTTP_X_CLOUDSCHEDULER_SCHEDULETIME": "2027-01-01T11:59:00Z"}
        with patch.dict(os.environ, {"BLACKICE_SHADOW_ONLY": "1"}), patch(
            "tools.cloud_shadow.check_shadow",
            return_value={"mode": "shadow", "decision": "unknown",
                          "would_dispatch": False, "reason": "dependency_error"},
        ):
            response = application(env, lambda status, headers: statuses.append(status))
        import json
        body = json.loads(b"".join(response))
        self.assertEqual(statuses, ["200 OK"])
        self.assertFalse(body["would_dispatch"])
        self.assertEqual(body["scheduled_at_utc"], "2027-01-01T11:59:00+00:00")
        self.assertGreaterEqual(body["start_delay_seconds"], 0)

    def test_github_run_fetch_uses_read_only_get_and_encoded_date(self):
        import json
        from io import BytesIO
        from tools.cloud_shadow import github_runs
        requests = []
        class Response(BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.close()
        def fake_open(request, timeout):
            requests.append(request)
            return Response(json.dumps({"total_count": 1, "workflow_runs": [
                run(NOW - timedelta(minutes=55)),
            ]}).encode())
        rows = github_runs(NOW, None, open_url=fake_open)
        self.assertEqual(len(rows), 1)
        self.assertEqual(requests[0].get_method(), "GET")
        self.assertIn("created=%3E%3D", requests[0].full_url)
        self.assertIsNone(requests[0].get_header("Authorization"))
