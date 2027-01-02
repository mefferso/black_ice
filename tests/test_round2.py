"""Targeted regressions for the three findings at d17fdb5."""
from copy import deepcopy
from dataclasses import asdict
from datetime import timedelta
from io import StringIO
from pathlib import Path
import json
from unittest import TestCase
from unittest.mock import patch

from blackice.forecast import MODEL_VERSION, build, point_forecast
from blackice.sources import HOUR, metar_reports, observations
import test_qa
from test_remediation import metar
from test_science import LOCATION, NIGHT, established, forcing, step
from tools.publication_watchdog import publication_time, read_publication, recovery_reason


class PhaseTiming(TestCase):
    def test_available_late_remarks_veto_active_and_zero_mrms(self):
        end = NIGHT + HOUR
        for amount, body, late_body, remarks in (
            (3, "-FZRA", "SN", "FZRAE57SNB57"),
            (0, "", "RA", "RAB57"),
        ):
            with self.subTest(amount=amount):
                earlier = metar(NIGHT.replace(minute=53), body)
                late = metar(end.replace(minute=5), late_body, remarks, kind="SPECI")
                qpes = {end: {"product": "MultiSensor_QPE_01H_Pass2", "points": {LOCATION["code"]: amount}}}
                as_of = end.replace(minute=10)
                actual = next(observations(LOCATION, [NIGHT], [earlier, late], qpes, as_of=as_of))
                self.assertIsNone(actual["phase"])
                self.assertEqual(actual["qpf_mm"], amount or None)
                self.assertEqual(actual["observation_epoch"], earlier["obsTime"])
                evidence = actual["phase_evidence"][-1]
                self.assertTrue(evidence["timing_only"])
                self.assertTrue(all(event["time"] == NIGHT.replace(minute=57).isoformat()
                                    for event in evidence["transitions"]))
                self.assertEqual(len(evidence["transitions"]), 2 if amount else 1)
                _, result = step(established(-5), actual)
                self.assertEqual(result["budget"]["allocated_precip_mm"], 0)
                self.assertEqual(result["budget"]["unresolved_precip_mm"], amount or None)
                self.assertLessEqual(result["budget"]["vapor_exchange_mm"], 0)
                self.assertAlmostEqual(result["budget"]["mass_residual_mm"], 0)
                self.assertAlmostEqual(result["budget"]["energy_residual_j_m2"], 0)

    def test_out_of_bin_weather_trace_and_unavailable_reports_do_not_leak(self):
        end = NIGHT + HOUR
        as_of = end.replace(minute=10)
        earlier = metar(NIGHT.replace(minute=53), "-FZRA")
        outside = metar(end.replace(minute=5), "SN FZFG", "SNB02 P0000 PWINO", kind="SPECI")
        received_later = dict(metar(end.replace(minute=6), "SN", "SNB57", kind="SPECI"),
                              receiptTime=end.replace(minute=12).isoformat())
        observed_later = metar(end.replace(minute=15), "SN", "SNB57", kind="SPECI")
        qpes = {end: {"product": "MultiSensor_QPE_01H_Pass2", "points": {LOCATION["code"]: 3}}}
        actual = next(observations(LOCATION, [NIGHT], [earlier, outside, received_later, observed_later],
                                   qpes, as_of=as_of))
        self.assertEqual(actual["phase"], "active")
        self.assertFalse(actual["freezing_fog"])
        self.assertEqual(len(actual["phase_evidence"]), 1)
        clear = metar(NIGHT.replace(minute=53), "")
        qpes[end]["points"][LOCATION["code"]] = 0
        zero = next(observations(LOCATION, [NIGHT], [clear, outside], qpes, as_of=as_of))
        self.assertEqual(zero["qpf_mm"], 0)
        self.assertEqual(zero["phase"], "none")

    def test_future_mrms_bin_is_not_used(self):
        end = NIGHT + HOUR
        earlier = metar(NIGHT - timedelta(minutes=7), "RA")
        routine = metar(NIGHT.replace(minute=53), "RA", "P0012")
        qpes = {end: {"product": "MultiSensor_QPE_01H_Pass2", "points": {LOCATION["code"]: 10}}}
        actual = next(observations(LOCATION, [NIGHT], [earlier, routine], qpes, as_of=NIGHT.replace(minute=55)))
        self.assertAlmostEqual(actual["qpf_mm"], 3.048)
        self.assertEqual(actual["qpe_product"], "METAR one-hour amount")

    def test_late_correction_does_not_replace_report_available_at_issuance(self):
        end = NIGHT + HOUR
        as_of = end.replace(minute=10)
        original = dict(metar(NIGHT.replace(minute=53), "-FZRA"), receiptTime=NIGHT.replace(minute=54).isoformat())
        correction = dict(metar(NIGHT.replace(minute=53), "SN", "COR"),
                          receiptTime=end.replace(minute=11).isoformat())
        with patch("blackice.sources.METAR_STATIONS", "KBTR"), patch(
            "blackice.sources.read_url", return_value=json.dumps([original, correction])
        ):
            reports, unavailable = metar_reports(as_of)
        self.assertEqual(reports, [original])
        self.assertEqual(unavailable, [])

    def test_build_keeps_offset_fallback_out_of_resumed_checkpoint(self):
        end = NIGHT + HOUR
        previous_report = metar(NIGHT - timedelta(minutes=7), "RA")
        routine = metar(NIGHT.replace(minute=53), "RA", "P0012")
        saved = {LOCATION["code"]: {NIGHT.isoformat(): {"bridge": asdict(established(-5))}}}
        for checkpoint, reports, amount in ((saved, [previous_report, routine], None),
                                            (saved, [routine], None),
                                            ({}, [previous_report, routine], 3.048)):
            with self.subTest(resumed=bool(checkpoint)), patch("blackice.forecast.SPINUP", 1), patch(
                "blackice.forecast.LOCATIONS", [LOCATION]
            ), patch("blackice.forecast.load_state", return_value=checkpoint), patch(
                "blackice.forecast.metar_reports", return_value=(reports, [])
            ), patch("blackice.forecast.qpe_hours", return_value={}), patch(
                "blackice.forecast.get_grid", return_value=(None, {})
            ):
                document, _ = build(end.replace(minute=10), Path("runtime"))
                self.assertEqual(document["stale_after_hours"], 7)
                self.assertEqual(len(document["points"][0]["hours"]), 72)
                actual = document["points"][0]["antecedent"][0]
                self.assertEqual(actual["qpf_mm"], amount)
                self.assertEqual(actual["metar_accumulation"]["reported_mm"], 3.048)

    def test_offset_fallback_uses_timed_remarks_only_inside_its_own_bounds(self):
        end = NIGHT + HOUR
        earlier = metar(NIGHT - timedelta(minutes=7), "-FZRA")
        routine = metar(NIGHT.replace(minute=53), "-FZRA", "P0012")
        for remark, expected in (("SNB50", None), ("SNB57", "active")):
            late = metar(end.replace(minute=5), "SN FZFG", remark + " P0000", kind="SPECI")
            actual = next(observations(LOCATION, [NIGHT], [earlier, routine, late], {},
                                       as_of=end.replace(minute=6)))
            self.assertAlmostEqual(actual["qpf_mm"], 3.048)
            self.assertEqual(actual["phase"], expected)
            self.assertFalse(actual["freezing_fog"])


class WatchdogCompatibility(TestCase):
    def test_legacy_and_current_invalid_display_enter_bounded_recovery(self):
        now = NIGHT + timedelta(minutes=30)
        fixture = test_qa.AuditPublication().document(lambda *_: True, lambda _: True)
        for version in ("4.0-experimental.4", MODEL_VERSION):
            fixture["model_version"] = version
            self.assertEqual(publication_time(fixture, now), NIGHT)
            for keys, new in ((("lat",), None), (("hours", 0, "road", "ice_mm"), None),
                              (("hours", 0, "road", "index"), 1000),
                              (("completeness", "antecedent"), None)):
                with self.subTest(version=version, field=keys[-1]):
                    candidate = deepcopy(fixture)
                    target = candidate["points"][0]
                    for key in keys[:-1]:
                        target = target[key]
                    if new is None:
                        del target[keys[-1]]
                    else:
                        target[keys[-1]] = new
                    with patch("tools.publication_watchdog.urlopen",
                               side_effect=lambda *_args, **_kwargs: StringIO(json.dumps(candidate))) as opening:
                        generated, _ = read_publication(now)
                    self.assertIsNone(generated)
                    self.assertEqual(opening.call_count, 2)
                    self.assertEqual(recovery_reason(now, generated, []), "dispatch")
                    self.assertEqual(recovery_reason(now, generated, [{"status": "queued"}]), "forecast in flight")
                    self.assertEqual(recovery_reason(now, generated, [
                        {"status": "completed", "createdAt": NIGHT.isoformat()},
                    ]), "retry cooldown")


class CheckpointCorruption(TestCase):
    def test_extreme_reservoirs_and_impossible_gap_counters_are_discarded(self):
        end = NIGHT + HOUR
        valid = asdict(established(-5))
        weather = forcing(-5, -5, wind=1, cloud=1)
        cases = [(key, value) for key in ("liquid", "snow", "refreezing", "active")
                 for value in (10**400, 1e308)]
        cases.extend((("warm_dry_hours", 8), ("thermal_gap", 1)))
        for key, value in cases:
            with self.subTest(field=key, kind=type(value).__name__):
                previous = {NIGHT.isoformat(): {"bridge": dict(valid, **{key: value}), "road": valid}}
                point, checkpoints = point_forecast(LOCATION, [NIGHT], [end], [weather], [weather],
                                                    previous, None, None)
                self.assertIsNone(checkpoints[NIGHT.isoformat()]["bridge"])
                self.assertEqual(checkpoints[NIGHT.isoformat()]["road"], valid)
                self.assertIsNone(point["hours"][0]["bridge"]["index"])
                self.assertEqual(point["hours"][0]["road"]["index"], 0)
