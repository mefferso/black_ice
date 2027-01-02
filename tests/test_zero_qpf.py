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

    def test_missing_amount_with_resolved_none_phase_does_not_latch(self):
        state, result = step(established(-5), forcing(-5, qpf=None, phase="none"))
        self.assertFalse(state.moisture_uncertain)
        # The amount itself is still missing, so a cold zero stays suppressed.
        self.assertIsNone(result["index"])
        self.assertIn("precipitation_amount", result["uncertainty"])
        self.assertEqual(result["budget"]["allocated_precip_mm"], 0)

    def test_warm_pavement_scores_zero_despite_latched_moisture_uncertainty(self):
        initial = established(12)
        initial.moisture_uncertain = True
        state, result = step(initial, forcing(12, 8))
        self.assertTrue(state.moisture_uncertain)
        self.assertEqual(result["index"], 0)
        self.assertIn("antecedent_moisture", result["uncertainty"])
        self.assertEqual(result["confidence"], "Low")

    def test_cold_pavement_keeps_zero_suppressed_by_moisture_uncertainty(self):
        initial = established(-5)
        initial.moisture_uncertain = True
        _, result = step(initial, forcing(-5, -8))
        self.assertIsNone(result["index"])
