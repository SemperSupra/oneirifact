import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1] / "site" / "review"


class StationaryReport(unittest.TestCase):
    def test_report(self):
        def read(name):
            return (ROOT / name).read_text(encoding="utf-8")

        status, review = [json.loads(read(name + ".json"))
                          for name in ("human-status", "volumetric")]
        data = status["stationary"]
        self.assertEqual(data, review["stationary"])
        self.assertEqual(status["as_of"], review["as_of"])
        self.assertIn(status["links"]["stationary"], read("human-status.html"))
        self.assertEqual(data["anatomical_acceptance"], "HOLD")
        self.assertEqual(data["remaining"], sum(data["by_layer"].values()))
        self.assertEqual(data["both"] + data["meshlab_only"] + data["meshlib_only"], 200)
        html = read("volumetric.html")
        rows = re.findall(r'<option value="(\w+)" data-m="([\d.]+)" data-f="([\d.]+)"', html)
        self.assertEqual({key: round(float(m) - float(f), 3) for key, m, f in rows},
                         {"fixed": -9.299, "reselected": 41.196, "joint_x": 38.476})
        self.assertEqual(data["shoulder_delta_mm"], {key: round(float(m) - float(f), 3)
                                                     for key, m, f in rows})
        for layer, count in data["by_layer"].items():
            self.assertIn(f'<label>{layer}<meter min="0" max="200" value="{count}"', html)
