"""Offline tests for tools/candidates.py on synthetic rows only."""
import json, os, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import candidates as cand

MIB = 2 ** 20


def ab_rows(n=80):
    return [dict(SeriesInstanceUID=f"9.9.1.{i}", StudyInstanceUID=f"9.9.2.{i}", PatientID=f"SYN_AB_{i:03}",
                 Collection="Pancreas-CT", Modality="CT", FileSize=(200 + i) * MIB, ImageCount=200,
                 CollectionURI="https://doi.org/10.7937/K9/TCIA.2016.tNB1kqBU",
                 LicenseName="Creative Commons Attribution 3.0 Unported License")
            for i in range(n)]


def c_rows():
    rows = []
    for i in range(1014):
        subject = f"SYN_C_{min(i, 899):03}"  # last 115 rows repeat subject 899
        rows.append(dict(SeriesInstanceUID=f"9.8.1.{i}", StudyInstanceUID=f"9.8.2.{i}", PatientID=subject,
                         Collection="FDG-PET-CT-Lesions", Modality="CT", ImageCount=400,
                         FileSize=(600 if i % 10 == 0 else 200) * MIB, CollectionURI="10.7937/gkr0-xv29 ",
                         LicenseName="Creative Commons Attribution 4.0 International License",
                         DateReleased="2026-08-17 00:00:00.0", ThirdPartyAnalysis="NO"))
    return rows


class CandidateTests(unittest.TestCase):
    def test_deterministic_gated_order(self):
        one = cand.build(ab_rows(), c_rows(), {})
        two = cand.build(list(reversed(ab_rows())), list(reversed(c_rows())), {})
        self.assertEqual(one, two)
        ab, c = one["pools"]["AB"], one["pools"]["C"]
        self.assertEqual(len(ab), 80 - 29)  # sizes 251..279 MiB exceed 250 MiB
        self.assertTrue(all(r["bytes"] <= 250 * MIB for r in ab))
        self.assertTrue(all(r["bytes"] <= 500 * MIB for r in c))
        self.assertNotIn("SYN_C_899", {r["subject"] for r in c})
        self.assertEqual(one["excluded"]["C"]["repeat visit"], 115)
        self.assertEqual([r["rank"] for r in c], list(range(1, len(c) + 1)))
        self.assertEqual([r["key"] for r in c], sorted(r["key"] for r in c))

    def test_seed_changes_order(self):
        base = cand.build(ab_rows(), c_rows(), {})["pools"]["AB"]
        old = cand.SEED
        try:
            cand.SEED = old + "-other"
            other = cand.build(ab_rows(), c_rows(), {})["pools"]["AB"]
        finally:
            cand.SEED = old
        self.assertNotEqual([r["series"] for r in base], [r["series"] for r in other])

    def test_rejects_bad_records(self):
        bad = [("FileSize", True), ("FileSize", 0), ("ImageCount", "200"), ("PatientID", " ")]
        for key, value in bad:
            rows = ab_rows()
            rows[3][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                cand.build(rows, c_rows(), {})
        dup = ab_rows()
        dup[1]["SeriesInstanceUID"] = dup[0]["SeriesInstanceUID"]
        with self.assertRaises(ValueError):
            cand.build(dup, c_rows(), {})
        with self.assertRaises(ValueError):
            cand.build(ab_rows(79), c_rows(), {})

    def test_wrong_source_rows_are_excluded(self):
        rows = c_rows()
        rows[1].update(DateReleased="2022-01-01")
        rows[2].update(LicenseName="Restricted")
        rows[3].update(CollectionURI="10.0000/other")
        rows[4].update(ThirdPartyAnalysis="YES")
        rows[5].update(Modality="PT")
        out = cand.build(ab_rows(), rows, {})["excluded"]["C"]
        for reason in ("release date", "licence", "collection DOI", "third-party analysis",
                       "collection or modality"):
            self.assertEqual(out[reason], 1, reason)

    def test_write_once_private_and_summary_hides_ids(self):
        with tempfile.TemporaryDirectory() as d:
            report = cand.build(ab_rows(), c_rows(), {"x.json": "0" * 64})
            path = os.path.join(d, "order.json")
            digest = cand.write_once(path, report)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                cand.write_once(path, report)
            text = json.dumps(cand.summary(report, digest))
            for token in ("9.9.1.", "9.8.1.", "SYN_"):
                self.assertNotIn(token, text)


if __name__ == "__main__":
    unittest.main()
