"""Research-only test suite. No production import or site behavior is changed."""
import unittest
from datetime import datetime, timedelta, timezone
from fractions import Fraction

from research.forcing_feasibility.feasibility import redistribute, HourWeight, OfficialBin, reconcile_phase

START = datetime(2027, 1, 2, 0, tzinfo=timezone.utc)
ISSUE = START - timedelta(hours=2)
AVAILABLE = START - timedelta(hours=1)

def weights(amounts=(0, 1, 2, 0, 3, 0)):
    return [HourWeight(START + timedelta(hours=i), START + timedelta(hours=i+1), a,
                       'HRRR', ISSUE, AVAILABLE, f'noaa/{i}', 'mm', 'grid-A', 'loc-A')
            for i, a in enumerate(amounts)]

def official(amount):
    return OfficialBin(START, START+timedelta(hours=6), amount, ISSUE, AVAILABLE,
                       'ndfd/url', 'mm', 'loc-A')

class FeasibilityTests(unittest.TestCase):
    def test_exact_total_and_dry_hours(self):
        result = redistribute(official('5.2'), weights(), START)
        self.assertEqual(sum(result), Fraction('5.2'))
        self.assertEqual(result, [0, Fraction(13,15), Fraction(26,15), 0, Fraction(13,5), 0])

    def test_missing_negative_or_dry_candidate_veto(self):
        for amount in (None, -1, float('nan'), float('inf')):
            self.assertIsNone(redistribute(official(5), weights((0, 1, amount, 0, 3, 0)), START))
        self.assertIsNone(redistribute(official(5), weights((0,)*6), START))
        self.assertIsNone(redistribute(official(None), weights(), START))
        self.assertIsNone(redistribute(official(0), weights(), START))
        self.assertEqual(redistribute(official(0), weights((0,)*6), START), [0]*6)

    def test_gaps_duplicates_and_late_or_mixed_cycles_veto(self):
        from dataclasses import replace
        w = weights()
        self.assertIsNone(redistribute(official(5), w[:-1], START))
        self.assertIsNone(redistribute(official(5), w[:-1]+[w[0]], START))
        for edited in (replace(w[1], available=START+timedelta(minutes=1)),
                       replace(w[1], available=None),
                       replace(w[1], initialization=ISSUE-timedelta(hours=1)),
                       replace(w[1], end=w[1].end+timedelta(hours=1)),
                       replace(w[1], units='in'),
                       replace(w[1], source='RRFS'),
                       replace(w[1], grid='grid-B'),
                       replace(w[1], location='loc-B')):
            self.assertIsNone(redistribute(official(5), [w[0], edited, *w[2:]], START))

    def test_official_source_clock_and_full_window_required(self):
        from dataclasses import replace
        b = official(5)
        for altered in (replace(b, end=b.end+timedelta(hours=6)),
                        replace(b, available=None),
                        replace(b, available=START+timedelta(minutes=1)),
                        replace(b, location='loc-B')):
            self.assertIsNone(redistribute(altered, weights(), START))
        self.assertIsNone(redistribute(b, weights(), START+timedelta(minutes=1)))

    def test_untimed_cam_category_cannot_fill_missing_ndfd_phase(self):
        self.assertIsNone(reconcile_phase(1, None, ['rain']))
        self.assertIsNone(reconcile_phase(1, 'none', ['rain']))
        self.assertIsNone(reconcile_phase(1, 'rain', ['active']))
        self.assertIsNone(reconcile_phase(1, 'rain', ['rain','snow']))
        self.assertIsNone(reconcile_phase(1, 'ice_pellets', ['ice_pellets']))
        self.assertEqual(reconcile_phase(1, 'rain', ['rain']), 'rain')
        self.assertIsNone(reconcile_phase(1, 'rain', None))
        self.assertIsNone(reconcile_phase(0, 'rain', ['rain']))
        self.assertEqual(reconcile_phase(0, 'none', []), 'none')

if __name__ == '__main__':
    unittest.main()
