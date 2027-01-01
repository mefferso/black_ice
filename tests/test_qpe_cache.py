import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blackice.sources import HOUR, LOCATIONS, mrms_url, qpe_hours
from test_science import NIGHT


class QpeCache(TestCase):
    def test_cache_validates_geometry_and_refetches_partial_or_corrupt_data(self):
        points = LOCATIONS[:2]
        end = NIGHT

        def result(when, locations, product, archive):
            return dict(product=product, url=mrms_url(when, product, archive),
                        points={point["code"]: 1 for point in locations})

        with TemporaryDirectory() as directory, patch("blackice.sources.mrms_points", side_effect=result) as fetch:
            root = Path(directory)
            qpe_hours([end], points, root, end)
            path = root / "qpe" / (end.strftime("%Y%m%d%H") + ".json")
            qpe_hours([end], points, root, end)
            self.assertEqual(fetch.call_count, 1)
            cache = json.loads(path.read_text())
            del cache["result"]["points"][points[0]["code"]]
            path.write_text(json.dumps(cache))
            qpe_hours([end], points, root, end)
            self.assertEqual(fetch.call_count, 2)
            path.write_text("{")
            qpe_hours([end], points, root, end)
            self.assertEqual(fetch.call_count, 3)
            moved = [dict(points[0], lat=points[0]["lat"] + .1), points[1]]
            qpe_hours([end], moved, root, end)
            self.assertEqual(fetch.call_count, 4)
            fetch.side_effect = OSError("outage")
            self.assertEqual(qpe_hours([end], points, root, end + 3 * HOUR)[end], {})

    def test_preliminary_replaced_by_final_and_final_reused(self):
        points = LOCATIONS[:1]
        end = NIGHT
        first = "MultiSensor_QPE_01H_Pass1"
        second = "MultiSensor_QPE_01H_Pass2"

        def result(product, weight):
            return dict(product=product, url=mrms_url(end, product), points={points[0]["code"]: weight})

        with TemporaryDirectory() as directory, patch("blackice.sources.mrms_points", side_effect=[
            OSError("final not yet available"), result(first, 1), result(second, 2),
        ]) as fetch:
            root = Path(directory)
            self.assertEqual(qpe_hours([end], points, root, end)[end]["product"], first)
            self.assertEqual(qpe_hours([end], points, root, end)[end]["product"], second)
            self.assertEqual(qpe_hours([end], points, root, end)[end]["points"][points[0]["code"]], 2)
            self.assertEqual(fetch.call_count, 3)
