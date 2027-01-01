import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research/phase2/cohort"))
from compare_iem_jan2024 import SOURCES, compare


def digest(data):
    return hashlib.sha256(data).hexdigest()


class IemExportVariantTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.original = Path(self.folder.name) / "original.csv"
        self.alternate = Path(self.folder.name) / "alternate.csv"
        self.header = b"station,obtime,tfs0,tfs1,tfs2,tfs3\n"
        self.rows = [
            b"RAMI4,2024-01-09T00:00:00,31,,,\n",
            b"RAMI4,2024-01-09T00:10:00,30,,,\n",
        ]
        raw = self.header + b"".join(self.rows)
        self.original.write_bytes(raw)
        patcher = patch.dict(SOURCES[0], {"sha256": digest(raw)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def check_alternate(self, data):
        self.alternate.write_bytes(data)
        return compare(self.original, self.alternate, digest(data))

    def test_reordered_rows_have_identical_values(self):
        result = self.check_alternate(self.header + b"".join(reversed(self.rows)))
        self.assertFalse(result["station_time_order_identical"])
        self.assertTrue(result["data_line_byte_multiset_identical"])
        self.assertEqual(result["changed_common_row_field_counts"], {})
        self.assertEqual(result["original_sorted_line_sha256"], result["alternate_sorted_line_sha256"])
        self.assertTrue(result["descriptive_summary_equal_excluding_raw_hash"])

    def test_temperature_change_is_not_proven_equivalent_by_summary(self):
        result = self.check_alternate(self.header + self.rows[0].replace(b",31,", b",32,") + self.rows[1])
        self.assertEqual(result["changed_common_row_field_counts"], {"tfs0": 1})
        self.assertFalse(result["data_line_byte_multiset_identical"])
        self.assertNotEqual(result["original_sorted_line_sha256"], result["alternate_sorted_line_sha256"])
        self.assertTrue(result["descriptive_summary_equal_excluding_raw_hash"])

    def test_wrong_hash_is_rejected(self):
        data = self.header + b"".join(reversed(self.rows))
        self.alternate.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            compare(self.original, self.alternate, "0" * 64)


if __name__ == "__main__":
    unittest.main()
