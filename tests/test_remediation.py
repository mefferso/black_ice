"""Counterexamples from independent Phase 1 QA."""
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blackice.forecast import point_forecast, validate
from blackice.model import State
from blackice.sources import HOUR, get_grid, observations
import test_qa
from test_qa import report
from test_science import LOCATION, NIGHT, established, forcing, step
from tools import publication_watchdog


def metar(when, weather, remarks="", kind="METAR"):
    return report(obsTime=int(when.timestamp()), temp=-5, dewp=-5, cover="OVC",
                  rawOb=f"{kind} KBTR {when:%d%H%M}Z 02005KT {weather} OVC010 M05/M05 RMK AO2 {remarks}")


class Remediation(TestCase):
    def test_49_fallback_uses_report_relative_window(self):
        reports = [metar(NIGHT.replace(hour=8, minute=53), "SN"),
                   metar(NIGHT.replace(hour=8, minute=57), "PL", kind="SPECI"),
                   metar(NIGHT.replace(minute=53), "-FZRA", "P0012")]
        actual = next(observations(LOCATION, [NIGHT], reports, {}))
        self.assertAlmostEqual(actual["qpf_mm"], 3.048)
        self.assertIsNone(actual["phase"])
        self.assertEqual(actual["metar_accumulation"]["start"], NIGHT.replace(hour=8, minute=53).isoformat())
        self.assertEqual(actual["metar_accumulation"]["end"], NIGHT.replace(minute=53).isoformat())
        _, output = step(established(-5), actual)
        self.assertEqual(output["budget"]["allocated_precip_mm"], 0)
        self.assertLessEqual(output["budget"]["vapor_exchange_mm"], 0)
        self.assertAlmostEqual(output["budget"]["mass_residual_mm"], 0)

    def test_49_metar_transition_remarks_veto_mrms_and_zero(self):
        for amount, weather, remarks in [(3, "-FZRA", "SNE15 FZRAB15 P0012"),
                                          (0, "", "RAB10E35")]:
            with self.subTest(amount=amount):
                qpe = {NIGHT + HOUR: {"product": "MultiSensor_QPE_01H_Pass2",
                                       "points": {LOCATION["code"]: amount}}}
                actual = next(observations(LOCATION, [NIGHT], [metar(NIGHT.replace(minute=53), weather, remarks)], qpe))
                if amount:
                    self.assertEqual(actual["qpf_mm"], amount)
                    self.assertIsNone(actual["phase"])
                else:
                    self.assertIsNone(actual["qpf_mm"])

    def test_49_midnight_clean_fallback_and_no_double_count_with_adjacent_mrms(self):
        midnight = NIGHT.replace(hour=0)
        earlier = midnight - timedelta(minutes=7)
        latest = midnight + timedelta(minutes=53)
        reports = [metar(earlier, "SN"), metar(latest, "-FZRA", "FZRAB0010 P0012")]
        actual = next(observations(LOCATION, [midnight], reports, {}))
        self.assertEqual(actual["phase"], "active")
        self.assertEqual(actual["phase_evidence"][0]["transitions"][0]["time"],
                         (midnight + timedelta(minutes=10)).isoformat())
        _, output = step(established(-5), actual)
        self.assertAlmostEqual(output["budget"]["allocated_precip_mm"], 3.048)
        self.assertLessEqual(output["budget"]["vapor_exchange_mm"], 0)
        self.assertAlmostEqual(output["budget"]["energy_residual_j_m2"], 0)
        radar = {"product": "MultiSensor_QPE_01H_Pass2", "points": {LOCATION["code"]: 2}}
        overlapping = next(observations(LOCATION, [midnight], reports, {midnight: radar}))
        self.assertIsNone(overlapping["qpf_mm"])
        self.assertAlmostEqual(overlapping["metar_accumulation"]["reported_mm"], 3.048)
        # MRMS uses only 00–01Z; neither the prior report nor its phase may bleed into that bin.
        clock_hour = next(observations(LOCATION, [midnight], reports, {midnight + HOUR: radar}))
        self.assertEqual(clock_hour["qpf_mm"], 2)
        self.assertEqual(clock_hour["phase"], "active")

    def test_49_partial_speci_and_unknown_interval_are_not_allocated(self):
        for latest in [metar(NIGHT.replace(minute=53), "-FZRA", "P0012", kind="SPECI"),
                       metar(NIGHT.replace(minute=53), "-FZRA", "P0012")]:
            actual = next(observations(LOCATION, [NIGHT], [latest], {}))
            self.assertTrue(actual["qpf_mm"] is None or actual["phase"] is None)
            _, output = step(established(-5), actual)
            self.assertEqual(output["budget"]["allocated_precip_mm"], 0)

    def test_50_rejects_incomplete_and_impossible_saved_state(self):
        weather = forcing(-5, -5, wind=1, cloud=1)
        complete = asdict(established(-5))
        for invalid in [dict(pavement=-5, substrate=-5, thermal_hours=20, moisture_uncertain=False),
                        dict(complete, pavement=-272.62), dict(complete, substrate=float("inf")),
                        dict(complete, warm_dry_hours=25),
                        {k:v for k,v in complete.items() if k != "thermal_gap"}]:
            with self.subTest(invalid=invalid):
                previous = {NIGHT.isoformat(): {"bridge": invalid, "road": complete}}
                point, checkpoints = point_forecast(LOCATION, [NIGHT], [NIGHT + HOUR], [weather],
                                                    [weather], previous, None, None)
                self.assertIsNone(checkpoints[NIGHT.isoformat()]["bridge"])
                self.assertEqual(checkpoints[NIGHT.isoformat()]["road"], complete)
                self.assertIsNone(point["hours"][0]["bridge"]["index"])
                self.assertEqual(point["hours"][0]["road"]["index"], 0)

    def test_52_rejects_glaze_index_mismatch_and_missing_episodes(self):
        for case in ("ice", "episodes"):
            with self.subTest(case=case):
                document = test_qa.AuditPublication().document(lambda *_: True, lambda _: True)
                point = document["points"][0]
                if case == "ice":
                    point["hours"][0]["bridge"]["ice_mm"] = 1
                else:
                    del point["episodes"]
                with self.assertRaises(ValueError):
                    validate(document)

    def test_52_requires_budgets_and_recomputes_partition_and_closure(self):
        document = test_qa.AuditPublication().document(lambda *_: True, lambda _: True)
        value = document["points"][0]["hours"][0]["bridge"]
        valid = value["budget"]
        for budget in (None, dict(valid, final_water_mm=0.1), dict(valid, allocated_precip_mm=0.01,
                       final_water_mm=0.01), dict(valid, final_energy_j_m2=1)):
            with self.subTest(budget=budget):
                value["budget"] = budget
                with self.assertRaises(ValueError):
                    validate(document)
        value["budget"] = valid
        self.assertEqual(validate(document), (30, 4320))

    def test_52_accepts_rounding_at_glaze_index_threshold_and_rejects_fabricated_episode(self):
        from blackice.forecast import episodes
        document = test_qa.AuditPublication().document(lambda *_: True, lambda _: True)
        point = document["points"][0]
        value = point["hours"][0]["bridge"]
        # 0.001499 mm can round to 0.001 mm while falling close to an index boundary.
        for index, exact, rounded in ((0, 0.001499, 0.001), (1, 0.001501, 0.002)):
            value.update(index=index, ice_mm=rounded, category="Low" if index else "Minimal")
            value["budget"].update(initial_water_mm=exact, final_water_mm=exact)
            point["episodes"]["bridge"] = episodes(point["hours"], "bridge")
            self.assertEqual(validate(document), (30, 4320))
        point["episodes"]["bridge"][0]["onset_by"] = point["hours"][1]["state_time"]
        with self.assertRaisesRegex(ValueError, "episodes"):
            validate(document)

    def test_47_invalid_recent_production_data_does_not_suppress_recovery(self):
        now = datetime.now(timezone.utc)
        for value in ['{}', json.dumps({"generated_at": now.isoformat()}), 'bad JSON']:
            with self.subTest(value=value), patch("tools.publication_watchdog.urlopen") as opening, patch(
                "tools.publication_watchdog.subprocess.check_output", return_value="[]"
            ), patch("tools.publication_watchdog.subprocess.run") as dispatch:
                response = opening.return_value.__enter__.return_value
                response.read.return_value = value
                publication_watchdog.main()
                dispatch.assert_called_once()

    def test_47_unreadable_or_future_publication_respects_recovery_guards(self):
        now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        for error in (TimeoutError("timeout"), OSError("404")):
            with patch("tools.publication_watchdog.urlopen", side_effect=error) as opening:
                generated, _ = publication_watchdog.read_publication(now)
                self.assertIsNone(generated)
                self.assertEqual(opening.call_count, 2)
        document = test_qa.AuditPublication().document(lambda *_: True, lambda _: True)
        document["generated_at"] = (now + HOUR).isoformat()
        with self.assertRaises(ValueError):
            publication_watchdog.publication_time(document, now)
        for status, ago, decision in (("queued", 100, "forecast in flight"),
                                      ("completed", 5, "retry cooldown"), ("completed", 45, "dispatch")):
            self.assertEqual(publication_watchdog.recovery_reason(now, None, [{
                "status": status, "createdAt": (now - timedelta(minutes=ago)).isoformat(),
            }]), decision)
        document["generated_at"] = NIGHT.isoformat()
        self.assertEqual(publication_watchdog.publication_time(document, now), NIGHT)

    def test_48_publishes_antecedent_effective_forcing_without_changing_raw_fields(self):
        weather = forcing(10, 5, wind=3, cloud=1)
        hours = [NIGHT + i * HOUR for i in range(3)]
        previous = {NIGHT.isoformat(): {name: asdict(State(10, 10, thermal_hours=20, moisture_uncertain=False))
                                        for name in ("bridge", "road")}}
        point, checkpoints = point_forecast(LOCATION, hours, [NIGHT + 3 * HOUR],
                                  [weather, dict(weather, air_c=None), weather], [weather], previous, None, None)
        row = point["antecedent"][1]
        self.assertIsNone(row["air_c"])
        self.assertEqual(row.get("thermal_interpolation", {}).get("effective", {}).get("air_c"), 10)
        self.assertEqual(row["qpf_mm"], weather["qpf_mm"])
        self.assertEqual(row["thermal_interpolation"]["before"], hours[0].isoformat())
        self.assertEqual(row["thermal_interpolation"]["after"], hours[2].isoformat())
        self.assertEqual(point["hours"][0]["bridge"]["confidence"], "Low")
        self.assertIn("thermal_interpolation", point["hours"][0]["bridge"]["uncertainty"])
        checkpoint = checkpoints[(hours[-1] + HOUR).isoformat()]["bridge"]
        self.assertEqual(checkpoint["thermal_interpolation"], row["thermal_interpolation"])
        gap, _ = point_forecast(LOCATION, hours, [NIGHT + 3 * HOUR],
                                [weather, dict(weather, air_c=None), dict(weather, air_c=None)],
                                [weather], previous, None, None)
        self.assertNotIn("thermal_interpolation", gap["antecedent"][1])
        self.assertIsNone(gap["hours"][0]["bridge"]["ice_mm"])

    def test_51_moved_location_does_not_use_legacy_discovery(self):
        old_url = "https://api.weather.gov/gridpoints/LIX/10,10"
        new_url = "https://api.weather.gov/gridpoints/LIX/20,20"
        moved = dict(LOCATION, lat=LOCATION["lat"] + .1)

        def read(url):
            return json.dumps({"properties": {"forecastGridData": new_url} if "/points/" in url else {}})

        with TemporaryDirectory() as directory, patch("blackice.sources.read_url", side_effect=read) as fetch:
            root = Path(directory)
            (root / "points").mkdir()
            (root / "points" / f"{moved['code']}.json").write_text(json.dumps({"url": old_url}))
            self.assertEqual(get_grid(moved, root)[0], new_url)
            self.assertNotIn(old_url, [call.args[0] for call in fetch.call_args_list])

    def test_51_cache_hit_then_moved_or_corrupt_cache_with_source_failure(self):
        url = "https://api.weather.gov/gridpoints/LIX/10,10"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "points" / f"{LOCATION['code']}.json"
            with patch("blackice.sources.read_url", side_effect=[
                json.dumps({"properties": {"forecastGridData": url}}), json.dumps({"properties": {}}),
                json.dumps({"properties": {}}),
            ]) as fetch:
                self.assertEqual(get_grid(LOCATION, root)[0], url)
                self.assertEqual(get_grid(LOCATION, root)[0], url)
                self.assertEqual(fetch.call_args.args[0], url)
                self.assertEqual(fetch.call_count, 3)
            for cache in (None, "{", json.dumps(dict(json.loads(path.read_text()), url="https://example.org/evil"))):
                if cache is not None:
                    path.write_text(cache)
                target = dict(LOCATION, lat=LOCATION["lat"] + .1) if cache is None else LOCATION
                with patch("blackice.sources.read_url", side_effect=OSError("source unavailable")) as fetch:
                    self.assertEqual(get_grid(target, root), (None, {}))
                    self.assertIn("/points/", fetch.call_args.args[0])
