"""AS-081 rehearsal: subject16.choose -> header plan -> subject17.verify_identity.
Assumptions: the PM injects the subject16/subject17 globals. A returned rank indexes
only the slot's pool (A/B use AB, C uses C). The plan maps the row's series, study and
images to SeriesInstanceUID, StudyInstanceUID and count. choose ignores the extra study
field. Synthetic tokens are valid UIDs.
Unproved: reason code names (unspecified, so only their types are checked); the meaning
of count on failure; subject and bytes continuity, which verify_identity cannot observe
(skipped, not passed); header provenance beyond matching the plan."""
import copy
import json
import unittest

FRAME = "1.2.3.30.1"


def _row(rank, n, images):
    return {"rank": rank, "series": f"1.2.3.10.{n}", "subject": f"subj-{n}",
            "bytes": 1000 * n, "images": images, "study": f"1.2.3.20.{n}"}


BASE_ORDER = {"pools": {"AB": [_row(1, 1, 3), _row(2, 2, 2), _row(3, 3, 4)],
                        "C": [_row(1, 7, 3), _row(2, 8, 2)]}}


def _h(slot, rank, outcome="accepted"):
    return {"slot": slot, "rank": rank, "outcome": outcome}


def _plan(row):
    return {"SeriesInstanceUID": row["series"], "StudyInstanceUID": row["study"],
            "count": row["images"]}


def _headers(row, n=None):
    n = row["images"] if n is None else n
    return [{"SeriesInstanceUID": row["series"], "StudyInstanceUID": row["study"],
             "SOPInstanceUID": f"{row['series']}.{i}", "FrameOfReferenceUID": FRAME,
             "Modality": "CT", "NumberOfFrames": 1,
             "ImageType": ["ORIGINAL", "PRIMARY", "AXIAL"]} for i in range(1, n + 1)]


def _tokens(order):
    toks = {FRAME}
    for rows in order["pools"].values():
        for r in rows:
            toks |= {r["series"], r["subject"], r["study"]}
            toks |= {h["SOPInstanceUID"] for h in _headers(r)}
    return toks


class SelectionToSeriesIdentity(unittest.TestCase):
    def setUp(self):
        self.order = copy.deepcopy(BASE_ORDER)
        self.pristine = copy.deepcopy(BASE_ORDER)
        self.outputs = []

    def tearDown(self):
        self.outputs = []

    # --- boundary wrappers -------------------------------------------------
    def choose(self, slot, history):
        out = subject16.choose(self.order, slot, copy.deepcopy(history))  # noqa: F821
        self.outputs.append(out)
        self.assertIsInstance(out, dict)
        self.assertEqual(set(out), {"ok", "rank", "reason"})
        self.assertIsInstance(out["ok"], bool)
        self.assertIsInstance(out["reason"], str)
        if out["ok"]:
            self.assertIs(type(out["rank"]), int)
        else:
            self.assertIsNone(out["rank"])
        self.assertEqual(self.order, self.pristine, "choose mutated the order")
        return out

    def verify(self, plan, headers):
        out = subject17.verify_identity(copy.deepcopy(plan), copy.deepcopy(headers))  # noqa: F821
        self.outputs.append(out)
        self.assertIsInstance(out, dict)
        self.assertEqual(set(out), {"ok", "reasons", "count"})
        self.assertIsInstance(out["ok"], bool)
        self.assertIs(type(out["count"]), int)
        reasons = out["reasons"]
        self.assertIsInstance(reasons, list)
        self.assertTrue(all(isinstance(r, str) for r in reasons))
        self.assertEqual(reasons, sorted(set(reasons)))
        self.assertEqual(out["ok"], reasons == [])
        return out

    def resolve(self, slot, rank):
        hits = [r for r in self.order["pools"]["C" if slot == "C" else "AB"]
                if r["rank"] == rank]
        self.assertEqual(len(hits), 1)
        return copy.deepcopy(hits[0])

    def assert_no_tokens(self):
        dump = json.dumps(self.outputs, default=repr)
        for tok in _tokens(self.pristine):
            self.assertNotIn(tok, dump)

    def selected_c(self):
        hist = [_h("A", 1), _h("B", 2)]
        res = self.choose("C", hist)
        self.assertTrue(res["ok"])
        self.assertEqual(res["rank"], 1)
        return self.resolve("C", res["rank"])

    # --- positive ----------------------------------------------------------
    def test_slot_a_selection_builds_verified_plan(self):
        res = self.choose("A", [])
        self.assertTrue(res["ok"])
        self.assertEqual(res["rank"], 1)
        row = self.resolve("A", res["rank"])
        out = self.verify(_plan(row), _headers(row))
        self.assertTrue(out["ok"])
        self.assertEqual(out["count"], row["images"])
        self.assert_no_tokens()

    def test_rank_is_local_to_pool(self):
        b = self.choose("B", [_h("A", 1)])
        self.assertTrue(b["ok"])
        self.assertEqual(b["rank"], 2)
        b_row = self.resolve("B", b["rank"])
        self.assertTrue(self.verify(_plan(b_row), _headers(b_row))["ok"])
        c_row = self.selected_c()
        ab_same_rank = self.resolve("A", 1)
        self.assertEqual(c_row["rank"], ab_same_rank["rank"])
        self.assertNotEqual(c_row["series"], ab_same_rank["series"])
        out = self.verify(_plan(c_row), _headers(c_row))
        self.assertTrue(out["ok"])
        self.assertEqual(out["count"], c_row["images"])
        self.assert_no_tokens()

    def test_rejection_shifts_rank_within_pool_and_plan_follows(self):
        res = self.choose("A", [_h("A", 1, "rejected")])
        self.assertTrue(res["ok"])
        self.assertEqual(res["rank"], 2)
        row = self.resolve("A", res["rank"])
        self.assertTrue(self.verify(_plan(row), _headers(row))["ok"])
        stale = self.resolve("A", 1)
        self.assertFalse(self.verify(_plan(stale), _headers(row))["ok"])
        self.assert_no_tokens()

    # --- negative ----------------------------------------------------------
    def test_substituted_candidate_sharing_rank_is_rejected(self):
        c_row = self.selected_c()
        wrong = self.resolve("A", c_row["rank"])
        self.assertEqual(wrong["images"], c_row["images"])  # isolate identity
        self.assertFalse(self.verify(_plan(wrong), _headers(c_row))["ok"])
        self.assertFalse(self.verify(_plan(c_row), _headers(wrong))["ok"])
        self.assert_no_tokens()

    def test_changed_study_and_changed_count_are_rejected(self):
        c_row = self.selected_c()
        hdrs = _headers(c_row)
        hdrs[1]["StudyInstanceUID"] = "1.2.3.20.99"
        self.assertFalse(self.verify(_plan(c_row), hdrs)["ok"])
        bad_study = dict(_plan(c_row), StudyInstanceUID="1.2.3.20.99")
        self.assertFalse(self.verify(bad_study, _headers(c_row))["ok"])
        recounted = dict(c_row, images=c_row["images"] + 1)
        self.assertFalse(self.verify(_plan(recounted), _headers(c_row))["ok"])
        self.assertFalse(
            self.verify(_plan(c_row), _headers(c_row, c_row["images"] - 1))["ok"])
        self.assert_no_tokens()

    def test_refused_selection_yields_no_verifiable_plan(self):
        for slot, hist in (("C", []), ("B", []), ("B", [_h("A", 2)])):
            with self.subTest(slot=slot, hist=hist):
                res = self.choose(slot, hist)
                self.assertFalse(res["ok"])
                self.assertIsNone(res["rank"])
        null_plan = {"SeriesInstanceUID": None, "StudyInstanceUID": None,
                     "count": None}
        self.assertFalse(self.verify(null_plan, [])["ok"])
        self.assert_no_tokens()

    # --- contract limitation (not a pass) ------------------------------------
    def test_subject_and_bytes_continuity_limitation(self):
        source = self.resolve("A",1)
        changed = dict(source,subject="different",bytes=1)
        self.assertNotEqual(source,changed)
        self.assertEqual(_plan(source),_plan(changed))
        self.assertEqual(_headers(source),_headers(changed))
        # Matching identifiers alone prove neither subject nor byte continuity.
        self.assertTrue(self.verify(_plan(source),_headers(changed))["ok"])
