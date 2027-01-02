from datetime import datetime, timezone
from dataclasses import asdict
import unittest

from blackice.forecast import ICING_SCOPE, SCHEMA, SIGNATURE, episodes, load_state, point_forecast, validate
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from blackice.model import State, SURFACES, advance
from blackice.sources import HOUR, LOCATIONS, grid_series, metar_phase, ndfd_hours, utc, weather_phase

NIGHT = datetime(2025, 1, 21, 9, tzinfo=timezone.utc)
DAY = NIGHT.replace(hour=18)
LOCATION = LOCATIONS[0]


def forcing(air=0, dew=-5, wind=2, cloud=0, qpf=0, phase="none", fog=False):
    return dict(air_c=air, dew_c=dew, wind_ms=wind, cloud=cloud,
                qpf_mm=qpf, phase=phase, freezing_fog=fog, flags=[])


def established(pavement, substrate=None, **values):
    return State(pavement, pavement if substrate is None else substrate,
                 thermal_hours=24, moisture_uncertain=False, **values)


def step(state, weather, mode="bridge", when=NIGHT):
    return advance(state, weather, when, LOCATION, SURFACES[mode])


class Science(unittest.TestCase):
    def test_rain_before_freeze(self):
        state, wet = step(established(6), forcing(6, 5, qpf=1, phase="rain", cloud=1))
        self.assertGreater(wet["liquid_mm"], .1)
        for hour in range(6):
            state, frozen = step(state, forcing(-6, -7), when=NIGHT + hour * HOUR)
        self.assertGreater(frozen["ice_mm"], 0)
        self.assertEqual(frozen["mechanism"], "Residual moisture refreezing")

    def test_rapid_temperature_drop_thermal_lag(self):
        weather = forcing(-7, -10, wind=5)
        _, bridge = step(established(3, 7), weather)
        _, road = step(established(3, 7), weather, "road")
        self.assertLess(bridge["pavement_c"], road["pavement_c"])
        self.assertGreater(road["pavement_c"], -7)

    def test_clear_versus_cloudy_night(self):
        _, clear = step(established(1), forcing(1, 0, cloud=0))
        _, cloudy = step(established(1), forcing(1, 0, cloud=1))
        self.assertLess(clear["pavement_c"], cloudy["pavement_c"])

    def test_bridge_ice_above_freezing_air(self):
        weather = forcing(1.2, -1.5, wind=.4)
        bridge = established(.2, 6, liquid=.5)
        road = established(1.5, 9, liquid=.5)
        for hour in range(3):
            bridge, deck = step(bridge, weather, when=NIGHT + hour * HOUR)
            road, grade = step(road, weather, "road", NIGHT + hour * HOUR)
        self.assertLess(deck["pavement_c"], 0)
        self.assertGreater(deck["ice_mm"], 0)
        self.assertGreater(grade["pavement_c"], 0)
        self.assertEqual(grade["ice_mm"], 0)

    def test_cold_dry(self):
        _, cold = step(established(-4), forcing(-4, -22))
        self.assertEqual(cold["index"], 0)

    def test_dry_radiational_cooling_never_creates_ice_or_liquid(self):
        for mode in SURFACES:
            state = established(-3)
            for hour in range(12):
                state, result = step(state, forcing(-1, -1.2, wind=2), mode, NIGHT + hour * HOUR)
                self.assertEqual(result["index"], 0)
                self.assertEqual(result["ice_mm"], 0)
                self.assertEqual(result["liquid_mm"], 0)
                self.assertEqual(result["budget"]["vapor_exchange_mm"], 0)
                self.assertAlmostEqual(result["budget"]["mass_residual_mm"], 0)
                self.assertIsNone(result["mechanism"])
            # No excluded dew/ice can later thaw, contaminate the film, and refreeze.
            state, thaw = step(state, forcing(8, 8), mode, DAY)
            state, refrozen = step(state, forcing(-6, -6), mode, NIGHT)
            self.assertEqual(thaw["liquid_mm"], 0)
            self.assertEqual(refrozen["ice_mm"], 0)

    def test_condensation_cannot_seed_a_later_precipitation_ice_event(self):
        state, warm = step(established(1), forcing(7, 7, cloud=1))
        self.assertEqual(warm["liquid_mm"], 0)
        self.assertEqual(warm["budget"]["vapor_exchange_mm"], 0)
        for hour in range(6):
            state, cold = step(state, forcing(-5, -5), when=NIGHT + hour * HOUR)
        self.assertEqual(cold["index"], 0)

    def test_prior_vapor_inclusive_checkpoint_is_rejected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            path.write_text(json.dumps({"signature": "old-vapor-model", "points": {"old": {"frost": 1, "liquid": .5}}}))
            self.assertEqual(load_state(path), {})
            path.write_text(json.dumps({"signature": SIGNATURE, "points": {"new": {}}}))
            self.assertEqual(load_state(path), {"new": {}})

    def test_no_precipitation_does_not_create_a_timing_episode(self):
        weather = forcing(-1, -1, wind=2)
        initial = {NIGHT.isoformat(): {name: asdict(established(-3)) for name in SURFACES}}
        axis = [NIGHT + (i+1)*HOUR for i in range(8)]
        point, _ = point_forecast(LOCATION,[NIGHT],axis,[weather],[weather]*8,initial,None,None)
        for mode in SURFACES:
            self.assertEqual(point["episodes"][mode], [])
            self.assertTrue(all(row[mode]["index"] == 0 for row in point["hours"]))

    def test_freezing_rain_drizzle_and_fog(self):
        self.assertEqual(weather_phase([{"weather": "freezing drizzle"}], .05), ("active", False))
        _, rain = step(established(-5), forcing(-4, -6, qpf=.6, phase="active"))
        self.assertEqual(rain["mechanism"], "Active icing")
        _, fog = step(established(-4), forcing(-1, -1, phase="none", fog=True))
        self.assertIsNone(fog["mechanism"])
        self.assertIsNone(fog["index"])
        self.assertEqual(fog["ice_mm"], 0)
        self.assertIn("accretion_unresolved", fog["uncertainty"])
        _, unresolved = step(established(-1), forcing(-1, -18, phase="active"))
        self.assertEqual(unresolved["category"], "Unknown")

    def test_snow_melts_then_refreezes(self):
        state, melted = step(established(1, 1, snow=.8), forcing(4, 2), when=DAY)
        self.assertGreater(melted["liquid_mm"], 0)
        for hour in range(4):
            state, frozen = step(state, forcing(-5, -7), when=NIGHT + hour * HOUR)
        self.assertGreater(frozen["ice_mm"], 0)

    def test_prolonged_cold_retains_ice(self):
        state = established(-8, refreezing=.6)
        weather = forcing(-8, -8, wind=0, cloud=1)
        for hour in range(36):
            state, output = step(state, weather, when=NIGHT + hour * HOUR)
        self.assertGreater(output["ice_mm"], .3)

    def test_daytime_solar_warming(self):
        weather = forcing(1, -.2)
        _, daylight = step(established(1), weather, when=DAY)
        _, night = step(established(1), weather)
        self.assertGreater(daylight["pavement_c"], night["pavement_c"])

    def test_missing_and_stale_are_unknown(self):
        state, output = step(established(-1, refreezing=.4), forcing(air=None))
        self.assertIsNone(output["index"])
        self.assertGreater(state.refreezing, 0)
        self.assertTrue(state.moisture_uncertain)
        _, missing_qpf = step(established(-1), forcing(-1, -10, qpf=None))
        self.assertEqual(missing_qpf["category"], "Unknown")
        stale, rows = ndfd_hours({"updateTime": (NIGHT - 14 * HOUR).isoformat()}, [NIGHT], NIGHT)
        self.assertIsNone(stale)
        self.assertIsNone(rows[0]["air_c"])

    def test_observed_state_continuity_and_no_forecast_feedback(self):
        initial = {NIGHT.isoformat(): {name: asdict(established(-5, refreezing=.6)) for name in SURFACES}}
        weather = forcing(-6, -6, cloud=1)
        _, checkpoint = point_forecast(LOCATION, [NIGHT], [NIGHT + HOUR], [weather],
                                        [forcing(30, 20)], initial, None, None)
        self.assertGreater(checkpoint[(NIGHT + HOUR).isoformat()]["bridge"]["refreezing"], .55)
        next_cycle, _ = point_forecast(LOCATION, [NIGHT + HOUR], [NIGHT + 2 * HOUR], [weather],
                                       [weather], checkpoint, None, None)
        self.assertGreater(next_cycle["hours"][0]["bridge"]["ice_mm"], .55)

    def test_risk_window_does_not_invent_end_in_missing_data(self):
        rows = [dict(interval_start=(NIGHT + i * HOUR).isoformat(),
                     state_time=(NIGHT + (i + 1) * HOUR).isoformat(), bridge={"index": value})
                for i, value in enumerate([60, 78, None, 45, 0])]
        first, second = episodes(rows, "bridge")
        self.assertEqual(first["peak_index"], 78)
        self.assertEqual(first["onset_status"], "first_sample")
        self.assertEqual(first["ending_status"], "gap")
        self.assertIsNone(first["ending_by"])
        self.assertEqual(second["onset_status"], "after_gap")
        self.assertEqual(second["ending_by"], rows[4]["state_time"])

    def test_publication_coverage_gate(self):
        with self.assertRaisesRegex(ValueError, "all legacy"):
            validate(dict(schema=SCHEMA, icing_scope=ICING_SCOPE, research_guidance=True, generated_at=NIGHT.isoformat(), points=[]))


class Sources(unittest.TestCase):
    def test_interval_totals_and_coverage(self):
        data = {"qpf": {"uom": "wmoUnit:mm",
                        "values": [{"validTime": NIGHT.isoformat() + "/PT6H", "value": 12}]}}
        axis = [NIGHT + i * HOUR for i in range(7)]
        self.assertEqual(grid_series(data, "qpf", axis, "mm", (0, 100), True), [2] * 6 + [None])
        self.assertEqual(grid_series(data, "qpf", axis, "cm", (0, 100), True), [None] * 7)

    def test_pop_is_not_precipitation_or_phase(self):
        _, rows = ndfd_hours({
            "updateTime": NIGHT.isoformat(),
            "probabilityOfPrecipitation": {"uom": "wmoUnit:percent", "values": [
                {"validTime": NIGHT.isoformat() + "/PT1H", "value": 90}]},
            "weather": {"values": [{"validTime": NIGHT.isoformat() + "/PT1H",
                                    "value": [{"weather": None}]}]},
        }, [NIGHT], NIGHT)
        self.assertEqual(rows[0]["pop"], 90)
        self.assertIsNone(rows[0]["qpf_mm"])

    def test_ndfd_null_weather_placeholder_adopts_phase_from_same_qpf_interval(self):
        axis = [NIGHT + i * HOUR for i in range(6)]
        _, rows = ndfd_hours({
            "updateTime": NIGHT.isoformat(),
            "quantitativePrecipitation": {"uom": "wmoUnit:mm", "values": [
                {"validTime": NIGHT.isoformat() + "/PT6H", "value": 6}]},
            "weather": {"values": [
                {"validTime": NIGHT.isoformat() + "/PT3H", "value": [{"weather": None}]},
                {"validTime": (NIGHT + 3 * HOUR).isoformat() + "/PT3H",
                 "value": [{"weather": "rain_showers"}]},
            ]},
        }, axis, NIGHT)
        self.assertEqual([row["phase"] for row in rows], ["rain"] * 6)
        self.assertTrue(all("same QPF interval" in " ".join(row["flags"]) for row in rows[:3]))
        self.assertFalse(any("same QPF interval" in " ".join(row["flags"]) for row in rows[3:]))

    def test_ndfd_placeholder_stays_unresolved_when_qpf_interval_phases_disagree(self):
        axis = [NIGHT + i * HOUR for i in range(6)]
        _, rows = ndfd_hours({
            "updateTime": NIGHT.isoformat(),
            "quantitativePrecipitation": {"uom": "wmoUnit:mm", "values": [
                {"validTime": NIGHT.isoformat() + "/PT6H", "value": 6}]},
            "weather": {"values": [
                {"validTime": NIGHT.isoformat() + "/PT2H", "value": [{"weather": None}]},
                {"validTime": (NIGHT + 2 * HOUR).isoformat() + "/PT2H",
                 "value": [{"weather": "rain"}]},
                {"validTime": (NIGHT + 4 * HOUR).isoformat() + "/PT2H",
                 "value": [{"weather": "snow"}]},
            ]},
        }, axis, NIGHT)
        self.assertEqual([row["phase"] for row in rows[:2]], [None, None])

    def test_metar_distinguishes_snow_and_freezing_fog(self):
        self.assertEqual(metar_phase("METAR KPQL +SN RMK AO2", 3), ("snow", False))
        self.assertEqual(metar_phase("METAR KPQL FZFG RMK AO2", 0), ("none", True))
        self.assertEqual(metar_phase("METAR KPQL CLR RMK AO2", 1), (None, False))

    def test_time_parse_requires_offset(self):
        with self.assertRaises(ValueError):
            utc("2025-01-01T00:00:00")




class ThermalGap(unittest.TestCase):
    def test_isolated_thermal_gap_preserves_known_fields_and_provenance(self):
        from blackice.forecast import fill_single_thermal_gaps
        gap = forcing(air=None, dew=-4)
        result = list(fill_single_thermal_gaps([forcing(-2), gap, forcing(4)]))
        self.assertEqual(result[1]["air_c"], 1)
        self.assertEqual(result[1]["dew_c"], -4)
        self.assertEqual(result[1]["qpf_mm"], 0)
        self.assertIn("interpolated", result[1]["flags"][0])
        self.assertIsNone(gap["air_c"])

    def test_long_gap_does_not_assert_ice_persistence_after_warm_cold_or_mixed_history(self):
        for temperatures in ([14] * 8, [-8] * 8, [-8] * 4 + [14] * 4):
            with self.subTest(temperatures=temperatures):
                gap = established(-3, refreezing=1)
                truth = established(-3, refreezing=1)
                rows = []
                for i, temperature in enumerate(temperatures):
                    when = NIGHT + i * HOUR
                    gap, missing = step(gap, forcing(air=None), when=when)
                    truth, actual = step(truth, forcing(temperature, temperature, cloud=1), when=when)
                    rows.append({"interval_start": when.isoformat(), "state_time": (when + HOUR).isoformat(), "bridge": missing})
                    self.assertIsNotNone(actual["budget"])
                if temperatures[0] > 0:
                    self.assertEqual(truth.refreezing, 0)
                if temperatures[-1] < 0:
                    self.assertGreater(truth.refreezing, 0)
                gap, resumed = step(gap, forcing(-6, -6, cloud=1), when=NIGHT + 8 * HOUR)
                self.assertIsNone(resumed["index"])
                self.assertIsNone(resumed["ice_mm"])
                self.assertAlmostEqual(resumed["budget"]["mass_residual_mm"], 0)
                self.assertAlmostEqual(resumed["budget"]["energy_residual_j_m2"], 0)
                rows.append({"interval_start": (NIGHT + 8 * HOUR).isoformat(), "state_time": (NIGHT + 9 * HOUR).isoformat(), "bridge": resumed})
                self.assertEqual(episodes(rows, "bridge"), [])


if __name__ == "__main__":
    unittest.main()
