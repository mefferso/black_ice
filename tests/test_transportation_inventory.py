"""Regression checks for inventory-only candidate extraction."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research.transportation.nbi_candidates import inventory


class TransportationInventoryTest(unittest.TestCase):
    def setUp(self):
        self.points = [{"name": "Existing town", "lat": 30.0, "lon": -90.0}]
        self.feature = {
            "properties": {"StateCode_BL01": 22, "BridgeNo_BID01": "test",
                           "Latitude_BL05": 30.0, "Longitude_BL06": -90.0,
                           "BridgeName_BID02": "Test crossing",
                           "BridgeLocation_BL11": "Test inventory anchor",
                           "Features": [{"FeatureLocation_BF02": "C",
                                         "FeatureName_BF03": "Test route", "LRSRouteID_BH06": "x"}]},
            "geometry": {"coordinates": [-90.0, 30.0]},
        }

    def extract(self, features):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "inventory.json"
            path.write_text(json.dumps({"features": features}))
            with patch("research.transportation.nbi_candidates.CANDIDATES",
                       {"LA": (22, {"test": "Candidate"})}):
                return inventory("LA", path, self.points)

    def test_inventory_only_and_distance(self):
        output = self.extract([self.feature])
        self.assertEqual(output["inventory_count"], 1)
        value = output["candidates"][0]
        self.assertEqual(value["distance_km"], 0)
        self.assertEqual(value["inventory_id"], "test")
        self.assertEqual(value["carried_features"][0]["route_id"], "x")
        self.assertNotIn("forecast", value)
        self.assertNotIn("pavement_temperature", value)

    def test_wrong_state_fails_closed(self):
        self.feature["properties"]["StateCode_BL01"] = 28
        with self.assertRaisesRegex(ValueError, "wrong state"):
            self.extract([self.feature])

    def test_coordinate_mismatch_fails(self):
        self.feature["geometry"]["coordinates"] = [-91.0, 30.0]
        with self.assertRaisesRegex(ValueError, "coordinates"):
            self.extract([self.feature])

    def test_duplicate_fails(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.extract([self.feature, self.feature])
