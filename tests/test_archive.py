from hashlib import sha256
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from tools.archive_forecast import package


class ForecastArchive(unittest.TestCase):
    def test_exact_forecast_with_auditable_issuance_and_no_overwrite(self):
        data = dict(research_guidance=True, schema=2, model_version="test", configuration="test-version",
                    generated_at="2025-02-01T00:23:45.000006+00:00", readiness={"status": "degraded"},
                    points=[{"hours": [{"interval_start": "2025-02-01T00:00:00+00:00",
                                       "state_time": "2025-02-01T01:00:00+00:00"}]}])
        content = json.dumps(data, indent=4).encode() + b"\n"
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "forecast.json"
            source.write_bytes(content)
            args = (source, Path(tmp) / "issued", "example-commit", "123", "2025-02-01T00:24:06Z")
            archive, month = package(*args)
            self.assertEqual(month, "2025-02")
            self.assertTrue(archive.name.endswith("20250201T002345000006Z.tar.gz"))
            with self.assertRaises(FileExistsError):
                package(*args)
            with tarfile.open(archive) as bundle:
                self.assertEqual(bundle.extractfile("forecast.json").read(), content)
                manifest = json.load(bundle.extractfile("manifest.json"))
                self.assertEqual(manifest["forecast_sha256"], sha256(content).hexdigest())
                self.assertEqual(manifest["generated_at"], data["generated_at"])
                self.assertEqual(manifest["pages_deployed_at"], "2025-02-01T00:24:06+00:00")
                self.assertEqual(manifest["readiness"], "degraded")
                self.assertEqual(manifest["git_revision"], "example-commit")
                self.assertEqual(manifest["last_state_time"], "2025-02-01T01:00:00+00:00")

    def test_invalid_forecast_does_not_replace_existing_archive(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "forecast.json"
            source.write_text("{")
            issued = root / "issued"
            issued.mkdir()
            existing = issued / "previous.tar.gz"
            existing.write_bytes(b"previous bytes")
            with self.assertRaises(ValueError):
                package(source, issued, "example-commit", "123", "2025-02-01T00:24:06Z")
            self.assertEqual(list(issued.iterdir()), [existing])
            self.assertEqual(existing.read_bytes(), b"previous bytes")
