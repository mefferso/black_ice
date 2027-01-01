import unittest

from test_science import established, forcing, step


class ZeroQpf(unittest.TestCase):
    def test_zero_with_absent_or_unresolved_phase_does_not_create_moisture_uncertainty(self):
        for temperature in (-5, 12):
            for phase in ("none", None):
                state, result = step(established(temperature), forcing(temperature, phase=phase))
                self.assertFalse(state.moisture_uncertain)
                self.assertEqual(result["index"], 0)
                self.assertEqual(result["budget"]["allocated_precip_mm"], 0)

    def test_contradictions_and_missing_evidence_stay_uncertain(self):
        for qpf, phase in ((0, "active"), (None, "rain"), (None, None), (1, None)):
            state, result = step(established(-5), forcing(-5, qpf=qpf, phase=phase))
            self.assertTrue(state.moisture_uncertain)
            self.assertIsNone(result["index"])
            self.assertEqual(result["budget"]["allocated_precip_mm"], 0)
