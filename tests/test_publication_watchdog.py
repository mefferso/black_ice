import unittest
from datetime import datetime, timedelta, timezone

from tools.publication_watchdog import recovery_reason


class Watchdog(unittest.TestCase):
    def test_missed_duplicate_and_failed_cycles(self):
        now = datetime(2027, 1, 1, 8, tzinfo=timezone.utc)
        old = now - timedelta(hours=8)

        def run(status, minutes_ago):
            return dict(status=status, createdAt=(now - timedelta(minutes=minutes_ago)).isoformat())

        self.assertEqual(recovery_reason(now, now - timedelta(hours=1), []), "fresh")
        self.assertEqual(recovery_reason(now, old, []), "dispatch")
        self.assertEqual(recovery_reason(now, old, [run("queued", 0)]), "forecast in flight")
        self.assertEqual(recovery_reason(now, old, [run("in_progress", 5)]), "forecast in flight")
        self.assertEqual(recovery_reason(now, old, [run("completed", 15)]), "retry cooldown")
        self.assertEqual(recovery_reason(now, old, [run("completed", 45)]), "dispatch")

    def test_six_hour_cadence_warning_and_recovery_grace(self):
        now = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
        for age in (6, 7):
            self.assertEqual(recovery_reason(now, now - timedelta(hours=age), []), "fresh")
        self.assertEqual(recovery_reason(now, now - timedelta(hours=7.999), []), "stale; recovery grace")
        self.assertEqual(recovery_reason(now, now - timedelta(hours=8), []), "dispatch")
        self.assertEqual(recovery_reason(now, None, []), "dispatch")
        self.assertEqual(recovery_reason(now, now + timedelta(minutes=1), []), "dispatch")
        self.assertEqual(recovery_reason(now, None, [{"status": "queued"}]), "forecast in flight")
