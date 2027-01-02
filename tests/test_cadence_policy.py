"""Cadence is publication metadata only: hourly forecast samples stay hourly."""
from datetime import datetime, timezone
from pathlib import Path
import unittest
from unittest.mock import patch
from io import StringIO
from contextlib import redirect_stdout

from tools import publication_cadence

ROOT = Path(__file__).resolve().parents[1]


class PublicationCadence(unittest.TestCase):
    def test_schedule_and_verification_policy(self):
        self.assertIn("cron: '23 0,6,12,18 * * *'", (ROOT / ".github/workflows/forecast.yml").read_text())
        # Recovery checks are lightweight and not scheduled forecast runs.
        self.assertIn("cron: '53 * * * *'", (ROOT / ".github/workflows/publication-watchdog.yml").read_text())
        self.assertIn("cron: '47 14 * * *'", (ROOT / ".github/workflows/publication-cadence.yml").read_text())

    def test_report_distinguishes_scheduled_delivery_from_recovery_and_actual_age(self):
        now = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
        with patch.object(publication_cadence, "api", return_value={"workflow_runs": []}), patch(
            "tools.publication_cadence.urlopen", side_effect=lambda *_a, **_k: StringIO(
                '{"generated_at": "2027-01-02T04:30:00Z", "stale_after_hours": 7, "readiness": {"status": "degraded"}}'
            )
        ), redirect_stdout(StringIO()) as buffer:
            publication_cadence.report(now)
        result = buffer.getvalue()
        self.assertIn("6-hour target (4 nominal scheduled starts per 24 hours)", result)
        self.assertIn("stale", result.lower())
        self.assertIn("recovery threshold 8 h", result)
        self.assertIn("schedule 0", result)
        self.assertIn("degraded", result)
        self.assertIn("No confirmed publication", result)
