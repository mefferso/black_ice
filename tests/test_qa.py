"""Regression fixtures corresponding to Dom's audit of ce650c0."""
from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from blackice.forecast import HORIZON, SCHEMA, SPINUP, completeness, episodes, publish, readiness, validate
from blackice.model import Settings
from blackice.sources import HOUR, LOCATIONS, grid_series, metar_phase, metar_reports, metar_thermal, ndfd_hours, observations, weather_phase
from test_science import NIGHT, LOCATION, established, forcing, step


def report(code="KBTR", minute=53, **updates):
    when = NIGHT.replace(minute=minute)
    return dict({"icaoId": code, "lat": LOCATION["lat"], "lon": LOCATION["lon"],
                 "obsTime": int(when.timestamp()), "temp": 10.6, "dewp": 2.8,
                 "wspd": 5, "cover": "CLR",
                 "rawOb": "METAR KBTR 210953Z AUTO 18005KT 10SM CLR 11/03 RMK T01060028"}, **updates)


class AuditSources(unittest.TestCase):
    def test_awc_obscured_sky_ovx_decodes_as_full_cloud_cover(self):
        # AWC encodes vertical visibility (dense fog, VV in the raw report)
        # with cover code OVX. An obscured sky is full cover; leaving OVX
        # unmapped decoded every fog report to cloud=None and censored
        # Pascagoula for two antecedent hours on 2027-01-02 (KPQL fogged in
        # 03:00-05:00Z) even though temperature, dew point and wind were
        # present and continuous.
        fog = report(code="KPQL", cover="OVX", temp=8.3, dewp=8.3,
                     clouds=[{"cover": "OVX", "base": 200}],
                     rawOb="SPECI KPQL 020400Z AUTO 00000KT 1/4SM FG VV002 08/08 A3022 RMK AO2 T00830083 $")
        (air, dew, wind, cloud), _ = metar_thermal(fog)
        self.assertEqual((air, dew), (8.3, 8.3))
        self.assertEqual(cloud, 1)
        layer_only = report(code="KPQL", cover=None, temp=8.3, dewp=8.3,
                            clouds=[{"cover": "OVX", "base": 100}],
                            rawOb="METAR KPQL 020453Z AUTO 00000KT 1/2SM FG VV001 08/08 A3022 RMK AO2 T00830083 $")
        self.assertEqual(metar_thermal(layer_only)[0][3], 1)


    def test_02_capped_batch_bisects_and_prefers_correction(self):
        def get(url):
            ids = url.partition("ids=")[2].partition("&")[0]
            if ids == "KBTR,KHUM":
                return json.dumps([report()] * 400)
            if ids == "KBTR":
                return json.dumps([report(minute=0), report(), report(rawOb=report()["rawOb"] + " COR")])
            return json.dumps([report(code="KHUM", minute=0)])
        with patch("blackice.sources.METAR_STATIONS", "KBTR,KHUM"), patch(
                "blackice.sources.read_url", side_effect=get) as api:
            rows, unavailable = metar_reports(NIGHT + HOUR)
        self.assertEqual(api.call_count, 3)
        self.assertEqual(len(rows), 3)
        self.assertTrue(any(row["rawOb"].endswith("COR") for row in rows))
        self.assertIn(("KHUM", int(NIGHT.timestamp())), {(row["icaoId"], row["obsTime"]) for row in rows})
        self.assertEqual(unavailable, [])

    def test_02_missing_reports_stay_missing(self):
        self.assertEqual(next(observations(LOCATION, [NIGHT], [], {}, ["KBTR"]))["observation_status"], "missing")

    def test_02_missing_qpe_with_clear_metar_resolves_phase_only(self):
        actual = next(observations(LOCATION, [NIGHT], [report()], {}))
        self.assertIsNone(actual["qpf_mm"])
        self.assertEqual(actual["phase"], "none")
        self.assertIn("METAR reports no precipitation", " ".join(actual["flags"]))
        self.assertIn("Antecedent precipitation unavailable", actual["flags"])

    def test_03_cor_discrepancy_and_alternative(self):
        suspect = report(temp=0, dewp=6, rawOb=report()["rawOb"] + " COR")
        fallback = report(code="KHDC", lon=LOCATION["lon"] + .04, temp=11, dewp=3)
        missing_wind = report(wspd=None)
        for bad in (suspect, missing_wind):
            row = next(observations(LOCATION, [NIGHT], [bad, fallback], {}))
            self.assertEqual(row["observation_station"], "KHDC")
            self.assertEqual(row["observation_age_minutes"], 7)
            self.assertAlmostEqual(row["air_c"], 10.6)
            self.assertIn("nearer report", " ".join(row["flags"]))
        row = next(observations(LOCATION, [NIGHT], [suspect], {}))
        self.assertIsNone(row["air_c"])
        self.assertIn("disagree", " ".join(row["flags"]))
        incoherent = report(temp=0, dewp=6, rawOb="METAR KBTR 210953Z AUTO CLR")
        self.assertIsNone(next(observations(LOCATION, [NIGHT], [incoherent], {}))["dew_c"])

    def test_03_station_switches_are_identified(self):
        next_report = report(code="KHDC", lat=LOCATION["lat"] + .06,
                             obsTime=int((NIGHT + HOUR).replace(minute=50).timestamp()))
        rows = list(observations(LOCATION, [NIGHT, NIGHT + HOUR], [report(), next_report], {}))
        self.assertTrue(rows[1]["observation_switched"])

    def test_04_precipitation_tokens_and_archived_fog_snow(self):
        cases = {"-RASN": None, "-SNRA": None, "UP": None, "-FZRA SN": None, "FZRA PL": None,
                 "-FZDZ": "active", "RA": "rain", "SN": "snow", "": "none", "+SN FZFG": "snow"}
        for codes, expected in cases.items():
            with self.subTest(codes=codes):
                raw = f"METAR KBTR 211600Z AUTO 36012KT 1/2SM {codes} OVC007 M03/M04 RMK AO2"
                self.assertEqual(metar_phase(raw, 0), (expected, "FZFG" in codes))
        self.assertEqual(metar_phase("METAR KNEW 211653Z FZFG RMK PWINO", 2.3), (None, True))
        self.assertEqual(weather_phase([{"weather": "freezing fog"}, {"weather": "snow"}], 3.4), ("snow", True))
        phase, fog = metar_phase("METAR KBTR 211600Z +SN FZFG RMK AO2", 3.4)
        _, item = step(established(-4), forcing(-3, -3, qpf=3.4, phase=phase, fog=fog, cloud=1))
        self.assertGreater(item["snow_swe_mm"], 3)
        self.assertLess(item["ice_mm"], .1)
        qpes = {NIGHT + HOUR: {"product": "test", "points": {LOCATION["code"]: 0}}}
        unsupported = report(rawOb="METAR KBTR 210953Z UP RMK AO2")
        actual = next(observations(LOCATION, [NIGHT], [unsupported], qpes))
        self.assertIsNone(actual["qpf_mm"])
        _, item = step(established(-3), actual)
        self.assertIsNone(item["index"])
        trace = report(rawOb=report()["rawOb"] + " P0000")
        self.assertIsNone(next(observations(LOCATION, [NIGHT], [trace], qpes))["qpf_mm"])

    def test_07_temporal_union_provenance_and_issuance(self):
        field = lambda items, unit="mm": {"qpf": {"uom": f"wmoUnit:{unit}", "values": [
            {"validTime": start.isoformat() + "/" + span, "value": amount} for start, span, amount in items]}}
        half = (NIGHT, "PT30M", 1)
        rest = (NIGHT + timedelta(minutes=30), "PT30M", 2)
        overlap = (NIGHT + timedelta(minutes=15), "PT45M", 2)
        full = (NIGHT, "PT1H", 1)
        for data in ([half, half], [half], [half, overlap], [full, (NIGHT, "PT1H", 2)]):
            self.assertEqual(grid_series(field(data), "qpf", [NIGHT], "mm", (0, 100), True), [None])
        provenance = [{}]
        self.assertEqual(grid_series(field([half, rest, half]), "qpf", [NIGHT], "mm",
                                     (0, 100), True, provenance), [3])
        self.assertEqual(len(provenance[0]["qpf"]), 2)
        self.assertEqual(provenance[0]["qpf"][1]["fraction"], 1)
        self.assertEqual(grid_series(field([full], "cm"), "qpf", [NIGHT], "mm", (0, 100), True), [None])
        self.assertEqual(grid_series(field([full, (NIGHT, "PT1H", 2)]), "qpf", [NIGHT]), [None])
        future = (NIGHT + timedelta(minutes=59)).isoformat()
        self.assertIsNone(ndfd_hours({"updateTime": future}, [NIGHT], NIGHT)[0])


    def test_10_metar_phase_transitions_leave_hourly_amount_unpartitioned(self):
        qpes = {NIGHT + HOUR: {"product": "MultiSensor_QPE_01H_Pass2",
                              "points": {LOCATION["code"]: 3.0}}}
        def weather(minute, code, station="KBTR", **updates):
            return report(code=station, minute=minute, temp=-3, dewp=-4, wspd=4, cover="OVC",
                          rawOb=f"SPECI {station} 2109{minute:02d}Z 02004KT {code} OVC007 M03/M04", **updates)

        for early, late in (("-SN", "-FZRA"), ("-FZRA", "-SN")):
            with self.subTest(order=(early, late)):
                rows = [weather(53, late), weather(15, early)]
                actual = next(observations(LOCATION, [NIGHT], rows, qpes))
                self.assertIsNone(actual["phase"])
                self.assertEqual(actual["qpf_mm"], 3)
                self.assertEqual(actual["observation_age_minutes"], 7)
                self.assertEqual(len(actual["phase_evidence"]), 2)
                self.assertIn("partition and transition time unresolved", " ".join(actual["flags"]))
                _, modeled = step(established(-5), actual)
                self.assertEqual(modeled["budget"]["unresolved_precip_mm"], 3)
                self.assertEqual(modeled["budget"]["allocated_precip_mm"], 0)
                self.assertEqual(modeled["snow_swe_mm"], 0)
                self.assertLess(modeled["ice_mm"], .1)
                self.assertNotEqual(modeled["category"], "Minimal")
                self.assertIn("precipitation_phase", modeled["uncertainty"])

        for unsupported in ("PL", "UP", "RMK PWINO"):
            for early, late in ((unsupported, "-FZRA"), ("-FZRA", unsupported)):
                with self.subTest(unsupported=unsupported, order=(early, late)):
                    evidence = []
                    for minute, code in ((15, early), (53, late)):
                        if code.startswith("RMK"):
                            item = weather(minute, "")
                            item["rawOb"] += " " + code
                        else:
                            item = weather(minute, code)
                        evidence.append(item)
                    actual = next(observations(LOCATION, [NIGHT], evidence, qpes))
                    self.assertIsNone(actual["phase"])
                    self.assertEqual(actual["qpf_mm"], 3)
                    self.assertTrue(any(row["unresolved_phase"] for row in actual["phase_evidence"]))
                    _, modeled = step(established(-5), actual)
                    self.assertEqual(modeled["budget"]["allocated_precip_mm"], 0)
                    self.assertEqual(modeled["budget"]["unresolved_precip_mm"], 3)

        # The accumulation begins just after 09Z. A different nearby station
        # and the previous accumulation's endpoint cannot contradict KBTR.
        single = next(observations(LOCATION, [NIGHT], [
            weather(53, "-SN FZFG"), weather(15, "-SN"), weather(0, "-FZRA"),
            weather(30, "-FZRA", station="KHDC", lon=LOCATION["lon"] + .05),
        ], qpes))
        self.assertEqual(single["phase"], "snow")
        self.assertTrue(single["freezing_fog"])
        self.assertEqual(len(single["phase_evidence"]), 2)
        _, modeled = step(established(-5), single)
        self.assertEqual(modeled["budget"]["allocated_precip_mm"], 3)
        self.assertGreater(modeled["snow_swe_mm"], 2.9)
        self.assertLess(modeled["ice_mm"], .1)

    def test_10_ndfd_unsupported_hydrometeors_veto_recognized_phase(self):
        for code in ("hail", "ice_crystals", "freezing_spray"):
            with self.subTest(unsupported=code):
                wx = [{"weather": "freezing_rain"}, {"weather": code}]
                self.assertEqual(weather_phase(wx, 3), (None, False))
                self.assertEqual(weather_phase(wx[::-1], 3), (None, False))
                self.assertEqual(weather_phase([{"weather": code}], 0), (None, False))
                _, hours = ndfd_hours({
                    "updateTime": NIGHT.isoformat(),
                    "weather": {"values": [{"validTime": NIGHT.isoformat() + "/PT1H", "value": wx}]},
                    "quantitativePrecipitation": {"uom": "wmoUnit:mm", "values": [
                        {"validTime": NIGHT.isoformat() + "/PT3H", "value": 9}]},
                }, [NIGHT], NIGHT)
                self.assertIsNone(hours[0]["phase"])
                self.assertEqual(hours[0]["qpf_mm"], 3)
                self.assertIn(code, " ".join(hours[0]["flags"]))
                self.assertIn("exact precipitation timing unresolved", " ".join(hours[0]["flags"]))
                self.assertEqual(hours[0]["ndfd_intervals"]["quantitativePrecipitation"][0]["end"],
                                 (NIGHT + 3 * HOUR).isoformat())

        self.assertEqual(weather_phase([{"weather": "freezing_rain"}, {"weather": "haze"}], 3), ("active", False))
        self.assertEqual(weather_phase([{"weather": "blowing_snow"}], 0), ("none", False))
        self.assertEqual(weather_phase([{"weather": "freezing_fog"}, {"weather": "snow"}], 3), ("snow", True))


class AuditModel(unittest.TestCase):
    def test_05_censor_gaps_and_bound_threshold_crossings(self):
        values = [0, None, 80, None, 60, 0]
        rows = [dict(interval_start=(NIGHT + i * HOUR).isoformat(),
                     state_time=(NIGHT + (i + 1) * HOUR).isoformat(), bridge={"index": value})
                for i, value in enumerate(values)]
        first, second = episodes(rows, "bridge")
        self.assertEqual(first["onset_status"], "after_gap")
        self.assertEqual(first["ending_status"], "gap")
        self.assertEqual(second["onset_status"], "after_gap")
        self.assertEqual(second["ending_status"], "bracketed")
        self.assertEqual(second["ending_by"], rows[5]["state_time"])
        self.assertEqual(first["peak_end"], rows[2]["state_time"])

    def test_06_accumulation_then_thaw_and_mass_energy_closure(self):
        initial = established(-7, active=5)
        state, frozen = step(initial, forcing(-5, -5, cloud=1, qpf=2, phase="active"))
        self.assertGreater(frozen["ice_mm"], 6.9)
        self.assertLessEqual(frozen["ice_mm"], 7.0)
        self.assertEqual(frozen["budget"]["allocated_precip_mm"], 2)
        self.assertEqual(frozen["index"], 100)
        self.assert_budget(frozen)
        for hour in range(1, 6):
            state, thaw = step(state, forcing(3, 2, wind=3, cloud=1), when=NIGHT + hour * HOUR)
            self.assert_budget(thaw)
        self.assertGreater(thaw["ice_mm"], 1)

    def test_06_rain_drains_and_snow_melts(self):
        _, rain = step(established(15), forcing(15, 15, cloud=1, qpf=10, phase="rain"))
        self.assertGreater(rain["budget"]["liquid_runoff_mm"], 8)
        self.assert_budget(rain)
        _, snowmelt = step(established(4, snow=1), forcing(8, 5), when=NIGHT.replace(hour=18))
        self.assertLess(snowmelt["snow_swe_mm"], 1)
        self.assert_budget(snowmelt)

    def assert_budget(self, result):
        self.assertAlmostEqual(result["budget"]["mass_residual_mm"], 0, places=9)
        self.assertAlmostEqual(result["budget"]["energy_residual_j_m2"], 0, places=6)

    def test_09_nonzero_low_glaze_does_not_displace_snow_status(self):
        # Preserve the separate snow indicator in the presence of real precipitation-derived glaze.
        settings = replace(Settings(), initial_thermal_hours=1)
        from blackice.model import assess
        item = assess(established(-3.52, snow=4.112, refreezing=.024), forcing(-3, -4), settings)
        self.assertEqual((item["category"], item["index"], item["snow_status"]), ("Low", 8, "unassessed"))


class AuditPublication(unittest.TestCase):
    def document(self, scored, observed):
        points = []
        for index, loc in enumerate(LOCATIONS):
            near_obs = observed(index)
            antecedent = [dict(observation_usable=near_obs, observation_age_minutes=5,
                               observation_status="usable" if near_obs else "missing",
                               observation_epoch=NIGHT.timestamp() if near_obs else None,
                               qpf_mm=0 if near_obs else None, phase="none" if near_obs else None,
                               flags=[], interval_start=(NIGHT + (i - SPINUP) * HOUR).isoformat(),
                               interval_end=(NIGHT + (i - SPINUP + 1) * HOUR).isoformat())
                          for i in range(SPINUP)]
            hours = []
            for lead in range(HORIZON):
                when = NIGHT + lead * HOUR
                row = dict(interval_start=when.isoformat(), state_time=(when + HOUR).isoformat(), **forcing())
                for surface in ("bridge", "road"):
                    usable = scored(index, lead, surface)
                    row[surface] = dict(index=0 if usable else None, category="Minimal" if usable else "Unknown",
                                        flags=[] if usable else ["fixture"],
                                        confidence="Limited" if usable else "Unavailable",
                                        drivers=[], snow_status="below_indicator" if usable else "unknown",
                                        pavement_c=0 if usable else None, liquid_mm=0 if usable else None,
                                        ice_mm=0 if usable else None, snow_swe_mm=0 if usable else None,
                                        uncertainty=[] if usable else ["antecedent_moisture"],
                                        budget=dict.fromkeys(("initial_water_mm", "final_water_mm", "allocated_precip_mm",
                                            "unresolved_precip_mm", "liquid_runoff_mm", "vapor_exchange_mm",
                                            "mass_residual_mm", "initial_energy_j_m2", "final_energy_j_m2",
                                            "external_energy_j_m2", "phase_energy_j_m2", "energy_residual_j_m2"), 0)
                                        if usable else None)
                hours.append(row)
            point = dict(**loc, ndfd_issued=NIGHT.isoformat(), hours=hours, antecedent=antecedent, episodes={"road": [], "bridge": []})
            point["completeness"] = completeness(point)
            points.append(point)
        return dict(schema=SCHEMA, icing_scope="precipitation_only", generated_at=NIGHT.isoformat(), stale_after_hours=3, research_guidance=True,
                    points=points, readiness=readiness(points))

    def test_08_zero_and_one_scored_are_explicit_abstentions(self):
        for count in (0, 1):
            document = self.document(lambda i, lead, s: count and i == lead == 0 and s == "bridge",
                                     lambda i: True)
            self.assertEqual(validate(document), (30, count))
            self.assertEqual(document["readiness"]["status"], "abstain")

    def test_08_partial_coast_and_missing_observations_are_degraded(self):
        document = self.document(lambda i, lead, s: i < 20, lambda i: i < 20)
        self.assertEqual(document["readiness"]["status"], "degraded")
        self.assertEqual(document["points"][20]["completeness"]["antecedent"]["thermal"], 0)
        self.assertIn("Limited antecedent", " ".join(document["readiness"]["reasons"]))
        validate(document)

    def test_invalid_forcing_and_surface_values_are_rejected(self):
        document = self.document(lambda *_: True, lambda _: True)
        row = document["points"][0]["hours"][0]
        for key, invalid in (("cloud", 1.1), ("qpf_mm", float("nan")), ("dew_c", 15), ("phase", "frost")):
            with self.subTest(key=key):
                original = row[key]
                row[key] = invalid
                with self.assertRaises(ValueError):
                    validate(document)
                row[key] = original
        for key, invalid in (("confidence", "Unavailable"), ("ice_mm", -1), ("pavement_c", None)):
            with self.subTest(key=key):
                original = row["bridge"][key]
                row["bridge"][key] = invalid
                with self.assertRaises(ValueError):
                    validate(document)
                row["bridge"][key] = original

    def test_08_source_outage_keeps_last_publication(self):
        document = self.document(lambda i, lead, s: False, lambda i: False)
        for p in document["points"]:
            p["ndfd_issued"] = None
        document["readiness"] = readiness(document["points"])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "forecast.json"
            target.write_text("last validated publication")
            with self.assertRaisesRegex(ValueError, "No usable NDFD"):
                publish(document, {}, root)
            self.assertEqual(target.read_text(), "last validated publication")
