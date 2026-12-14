"""Offline tests for tools/series_gate.py with synthetic header dicts only."""
import json, math, random, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import series_gate as sg


def series(n=50, step=2.5, age="045Y", orient=(1, 0, 0, 0, 1, 0)):
    return [dict(SeriesInstanceUID="9.7.1", SOPInstanceUID=f"9.7.2.{i}", Modality="CT",
                 ImagePositionPatient=[-200.0, -180.0, 100.0 - i * step],
                 ImageOrientationPatient=list(orient), PixelSpacing=[0.7, 0.7],
                 Rows=512, Columns=512, SliceThickness=2.5, PatientAge=age)
            for i in range(n)]


class GateTests(unittest.TestCase):
    def assertReason(self, result, text):
        self.assertFalse(result["ok"])
        self.assertTrue(any(text in r for r in result["reasons"]), result["reasons"])

    def test_regular_series_passes_in_any_order(self):
        h = series()
        random.Random(4).shuffle(h)
        r = sg.gate(h, 50)
        self.assertTrue(r["ok"], r["reasons"])
        self.assertEqual(r["summary"]["spacing_mm"], 2.5)
        self.assertEqual(r["summary"]["extent_mm"], 122.5)
        self.assertNotIn("9.7", json.dumps(r))

    def test_oblique_but_consistent_orientation_passes(self):
        c, s = math.cos(0.2), math.sin(0.2)
        h = series(orient=(1, 0, 0, 0, c, -s))
        normal = sg._cross([1, 0, 0], [0, c, -s])
        for i, x in enumerate(h):  # place slices along the tilted normal
            x["ImagePositionPatient"] = [-200.0 + 0 * i, -180.0 + normal[1] * 2.5 * i,
                                         100.0 + normal[2] * 2.5 * i]
        r = sg.gate(h, 50)
        self.assertTrue(r["ok"], r["reasons"])

    def test_failures(self):
        cases = []
        h = series(); cases.append((h, 51, "instance count"))
        h = series(); h[3]["SOPInstanceUID"] = h[2]["SOPInstanceUID"]; cases.append((h, 50, "duplicate instance"))
        h = series(); h[3]["SeriesInstanceUID"] = "9.7.9"; cases.append((h, 50, "more than one series"))
        h = series(); h[3]["Modality"] = "PT"; cases.append((h, 50, "modality"))
        h = series(); h[3]["Rows"] = 256; cases.append((h, 50, "matrix"))
        h = series(); h[3]["PixelSpacing"] = [0.8, 0.8]; cases.append((h, 50, "pixel spacing"))
        h = series(); h[3]["ImagePositionPatient"] = list(h[2]["ImagePositionPatient"]); cases.append((h, 50, "duplicate slice"))
        h = series(); del h[20]; cases.append((h, 49, "gap"))
        h = series(); h[10]["ImagePositionPatient"][2] += 0.4; cases.append((h, 50, "not uniform"))
        h = series(); h[10]["ImageOrientationPatient"] = [1, 0, 0, 0, 0.99, 0.141]; cases.append((h, 50, "orientation varies"))
        h = series(); h[10]["ImagePositionPatient"][0] += 5; cases.append((h, 50, "within the plane"))
        h = series(orient=(1, 0, 0, 1, 0, 0)); cases.append((h, 50, "orthonormal"))
        h = series(age="017Y"); cases.append((h, 50, "not an adult"))
        h = series(age="216M"); h[0]["PatientAge"] = "017Y"; cases.append((h, 50, "inconsistent"))
        h = series(age=None); cases.append((h, 50, "age unknown"))
        h = series(age="45"); cases.append((h, 50, "age unknown"))
        for headers, expected, text in cases:
            with self.subTest(text=text):
                self.assertReason(sg.gate(headers, expected), text)

    def test_ages(self):
        for value, years in [("045Y", 45), ("018Y", 18), ("216M", 18), ("006W", 0),
                             ("030D", 0), (" 045Y ", 45), ("45Y", None), ("", None), (None, None)]:
            with self.subTest(value=value):
                self.assertEqual(sg.age_years(value), years)
        self.assertTrue(sg.gate(series(age="018Y"), 50)["ok"])

    def test_unreadable_values_fail_closed(self):
        for bad in (None, [0, 0], [0, 0, float("nan")], [True, 0, 0], "1\\2\\3"):
            h = series()
            h[5]["ImagePositionPatient"] = bad
            with self.subTest(bad=bad):
                self.assertReason(sg.gate(h, 50), "unreadable")
        self.assertReason(sg.gate([], 0), "no instances")


if __name__ == "__main__":
    unittest.main()
