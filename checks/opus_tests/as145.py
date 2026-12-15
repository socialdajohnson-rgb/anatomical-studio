"""AS-145 integration rehearsal: subject105.assess with the real subject17.verify_identity
injected as identity, plus recording geometry and pixels stubs. Assumes the PM binds the
globals subject105 and subject17 before loading. Assumes assess tolerates the extra
identity keys ('reasons', 'count'). Schema choices are collected in ADAPTER for PM review.
Unproved: real geometry and pixel behaviour (stubbed here), absence of pixel-buffer deep
copies, and leakage of exception text from the real identity, which cannot be forced to
raise. Synthetic data only; no clinical meaning."""

import copy
import json
import unittest

# Adapter: unspecified result and schema choices, for later PM review.
ADAPTER = {
    "result_keys": frozenset({"ok", "stage", "required_bytes"}),
    "accept_stage": "visual_review",
    # Spec gap: assess accepts any strict positive count, while verify_identity requires
    # at least 2 headers. Either stage is acceptable for a one-instance plan.
    "single_instance_stages": frozenset({"input", "identity"}),
    # verify_identity returns reasons and count beyond 'ok'. Assumed to be ignored.
    "identity_extra_keys_tolerated": True,
    # geometry is assumed to receive plan["count"] as its second positional argument.
    "geometry_second_arg": "plan_count",
}

ALLOWED = frozenset({"1.2.840.10008.1.2.1"})
BUDGET = 64 * 1024 * 1024
BYTES_PER_INSTANCE = 512 * 512 * 2
SERIES, STUDY, FRAME = "1.999.1.1", "1.999.1", "1.999.2.1"


def _subject(name):
    found = globals().get(name)
    if found is None:
        raise AssertionError(f"PM must supply global {name}; nothing was exercised")
    return found


def make_case(n, *, frame=FRAME):
    plan = {"SeriesInstanceUID": SERIES, "StudyInstanceUID": STUDY, "count": n}
    headers = [
        {"SeriesInstanceUID": SERIES, "StudyInstanceUID": STUDY,
         "SOPInstanceUID": f"1.999.3.{i + 1}", "FrameOfReferenceUID": frame,
         "Modality": "CT", "NumberOfFrames": 1,
         "ImageType": ["ORIGINAL", "PRIMARY", "AXIAL"]}
        for i in range(n)
    ]
    return plan, headers


def fail(stage):
    return {"ok": False, "stage": stage, "required_bytes": 0}


class Rig:
    """Real identity, recording geometry and pixels, and one shared call log."""

    def __init__(self, geometry_ok=True, pixel_bytes=None):
        self.log, self.geometry_args, self.pixels_args = [], None, None
        self._geometry_ok, self._pixel_bytes = geometry_ok, pixel_bytes

    def identity(self, plan, headers):
        self.log.append("identity")
        return _subject("subject17").verify_identity(plan, headers)

    def geometry(self, headers, count):
        self.log.append("geometry")
        self.geometry_args = (headers, count)
        return {"ok": self._geometry_ok}

    def pixels(self, headers, allowed, budget):
        self.log.append("pixels")
        self.pixels_args = (headers, allowed, budget)
        per = BYTES_PER_INSTANCE * len(headers)
        return {"ok": True, "required_bytes": per if self._pixel_bytes is None else self._pixel_bytes}

    def run(self, plan, headers, budget=BUDGET):
        return _subject("subject105").assess(
            plan, headers, ALLOWED, budget,
            identity=self.identity, geometry=self.geometry, pixels=self.pixels)


def _dup_sop(p, h): h[1]["SOPInstanceUID"] = h[0]["SOPInstanceUID"]
def _mixed_frame(p, h): h[-1]["FrameOfReferenceUID"] = "1.999.2.2"
def _mixed_study(p, h): h[0]["StudyInstanceUID"] = "1.999.4"
def _plan_series(p, h): p["SeriesInstanceUID"] = "1.999.1.2"
def _localizer(p, h): h[0]["ImageType"] = ["ORIGINAL", "PRIMARY", "LOCALIZER"]
def _scout(p, h): h[-1]["ImageType"] = ["DERIVED", "SCOUT"]
def _multiframe(p, h): h[0]["NumberOfFrames"] = 2
def _leading_zero(p, h): h[1]["SOPInstanceUID"] = "1.999.03.1"
def _overlong(p, h): h[0]["SOPInstanceUID"] = "1." + "9" * 63
def _modality(p, h): h[0]["Modality"] = "MR"
def _missing_frame(p, h): del h[1]["FrameOfReferenceUID"]
def _int_uid(p, h): h[0]["SOPInstanceUID"] = 5


IDENTITY_REJECTIONS = [
    ("duplicate_sop", 3, _dup_sop), ("mixed_frame", 4, _mixed_frame),
    ("mixed_study", 2, _mixed_study), ("plan_series_mismatch", 3, _plan_series),
    ("localizer", 2, _localizer), ("scout", 5, _scout),
    ("multiframe", 3, _multiframe), ("leading_zero_uid", 3, _leading_zero),
    ("overlong_uid", 2, _overlong), ("non_ct", 4, _modality),
    ("missing_frame", 3, _missing_frame), ("non_string_uid", 2, _int_uid),
]


class IdentityGateShortCircuit(unittest.TestCase):

    def setUp(self):
        _subject("subject105")
        _subject("subject17")

    def test_consistent_series_reaches_visual_review_for_varied_counts(self):
        for n in (2, 3, 7):
            with self.subTest(count=n):
                plan, headers = make_case(n)
                before = copy.deepcopy((plan, headers))
                rig = Rig()
                result = rig.run(plan, headers)
                self.assertEqual(result, {"ok": True, "stage": ADAPTER["accept_stage"],
                                          "required_bytes": BYTES_PER_INSTANCE * n})
                self.assertEqual(set(result), ADAPTER["result_keys"])
                self.assertEqual(rig.log, ["identity", "geometry", "pixels"])
                self.assertEqual(rig.geometry_args, (headers, n))
                self.assertEqual(rig.pixels_args, (headers, ALLOWED, BUDGET))
                self.assertEqual((plan, headers), before)

    def test_rejected_identity_never_permits_geometry_or_budget(self):
        for name, n, mutate in IDENTITY_REJECTIONS:
            with self.subTest(case=name):
                plan, headers = make_case(n)
                mutate(plan, headers)
                # Fixture guard only. The expected rejection comes from the mutation design.
                self.assertFalse(_subject("subject17").verify_identity(plan, headers)["ok"])
                rig = Rig()
                result = rig.run(plan, headers)
                self.assertEqual(result, fail("identity"))
                self.assertEqual(rig.log, ["identity"])
                self.assertIsNone(rig.geometry_args)
                self.assertIsNone(rig.pixels_args)
                text = json.dumps(result)
                for leaked in ("reasons", SERIES, STUDY, FRAME, "1.999.3."):
                    self.assertNotIn(leaked, text)

    def test_single_instance_plan_stops_before_geometry(self):
        plan, headers = make_case(1)
        self.assertFalse(_subject("subject17").verify_identity(plan, headers)["ok"])
        rig = Rig()
        result = rig.run(plan, headers)
        self.assertFalse(result["ok"])
        self.assertEqual(result["required_bytes"], 0)
        self.assertIn(result["stage"], ADAPTER["single_instance_stages"])
        self.assertNotIn("geometry", rig.log)
        self.assertNotIn("pixels", rig.log)

    def test_miscounted_plan_is_refused_before_identity(self):
        for count, n in ((3, 2), (2, 4), (6, 5)):
            with self.subTest(count=count, headers=n):
                plan, headers = make_case(n)
                plan["count"] = count
                rig = Rig()
                self.assertEqual(rig.run(plan, headers), fail("input"))
                self.assertEqual(rig.log, [])

    def test_forged_counts_and_budgets_are_refused_before_identity(self):
        cases = [("bool_count", True, 1, BUDGET), ("str_count", "2", 2, BUDGET),
                 ("float_count", 2.0, 2, BUDGET), ("zero_count", 0, 0, BUDGET),
                 ("bool_budget", 2, 2, True), ("zero_budget", 2, 2, 0),
                 ("float_budget", 2, 2, float(BUDGET))]
        for name, count, n, budget in cases:
            with self.subTest(case=name):
                plan, headers = make_case(n)
                plan["count"] = count
                rig = Rig()
                self.assertEqual(rig.run(plan, headers, budget=budget), fail("input"))
                self.assertEqual(rig.log, [])

    def test_identity_pass_still_honours_downstream_stops(self):
        plan, headers = make_case(3)
        rig = Rig(geometry_ok=False)
        self.assertEqual(rig.run(plan, headers), fail("geometry"))
        self.assertEqual(rig.log, ["identity", "geometry"])
        plan, headers = make_case(3)
        rig = Rig(pixel_bytes=BUDGET + 1)
        self.assertEqual(rig.run(plan, headers), fail("pixels"))
        self.assertEqual(rig.log, ["identity", "geometry", "pixels"])

    def test_each_run_starts_from_clean_state(self):
        rejected_plan, rejected_headers = make_case(3)
        _dup_sop(rejected_plan, rejected_headers)
        first = Rig()
        self.assertEqual(first.run(rejected_plan, rejected_headers), fail("identity"))
        plan, headers = make_case(3)
        second = Rig()
        self.assertEqual(second.run(plan, headers)["stage"], ADAPTER["accept_stage"])
        self.assertEqual(first.log, ["identity"])
        self.assertEqual(second.log, ["identity", "geometry", "pixels"])