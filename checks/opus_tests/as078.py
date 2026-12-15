"""AS-078 generative regression suite for contract AS-029 make_case (synthetic only).

`subject` is injected by the manager; only subject.make_case is used. Slice order is
recomputed by projecting ImagePositionPatient onto row x column, never from list order."""
import copy
import json
import math
import random
import unittest
from collections import Counter

FAULTS = ("missing", "duplicate", "mixed_frame", "scout", "shift",
          "inconsistent_spacing", "unknown_age", "zero_scale", "multiframe")
FIXED = {"Modality": "CT", "PatientAge": "045Y", "BitsAllocated": 16, "BitsStored": 12,
         "HighBit": 11, "PixelRepresentation": 1, "SamplesPerPixel": 1, "NumberOfFrames": 1,
         "PhotometricInterpretation": "MONOCHROME2", "RescaleSlope": 1,
         "RescaleIntercept": -1024, "TransferSyntaxUID": "1.2.840.10008.1.2.1"}
UIDS = ("StudyInstanceUID", "SeriesInstanceUID", "FrameOfReferenceUID", "SOPInstanceUID")
GEOM = ("ImagePositionPatient", "ImageOrientationPatient", "PixelSpacing", "Rows", "Columns",
        "SliceThickness")
# Synthetic values may be rounded: orientation within OTOL, positions/gaps within GTOL.
OTOL, GTOL, DIGITS = 1e-5, 1e-3, "0123456789"
# Contract names faults but not their exact form, so each accepts a small set of oracle codes.
SIGNATURE = {
    "missing": {"count", "gaps", "missing_key"},  # missing slice OR missing attribute
    "duplicate": {"dup_sop", "dup_pos"},
    "mixed_frame": {"mixed_FrameOfReferenceUID"},
    "scout": {"orient", "offaxis", "gaps", "dup_pos"},
    "shift": {"gaps", "offaxis"},
    "inconsistent_spacing": {"mixed_PixelSpacing", "mixed_SliceThickness", "gaps", "pixel"},
    "unknown_age": {"PatientAge"},
    "zero_scale": {"RescaleSlope", "pixel"},
    "multiframe": {"NumberOfFrames"},
}
# "Exactly intended differences": order-free field multisets vs the same-seed baseline.
# SOPInstanceUID is excluded because re-minting identifiers is not ruled out.
ONE_CHANGE = {
    "mixed_frame": {"FrameOfReferenceUID"}, "shift": {"ImagePositionPatient"},
    "unknown_age": {"PatientAge"}, "zero_scale": {"RescaleSlope", "PixelSpacing"},
    "multiframe": {"NumberOfFrames"},
    "inconsistent_spacing": {"PixelSpacing", "SliceThickness", "ImagePositionPatient"},
}


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _vec(v, n):
    return isinstance(v, list) and len(v) == n and all(_num(x) for x in v)


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _normal(h):
    o = h["ImageOrientationPatient"]
    return _cross(o[:3], o[3:])


def _uid(u):
    return (isinstance(u, str) and 0 < len(u) <= 64
            and all(p and all(ch in DIGITS for ch in p) for p in u.split(".")))


def _canon(h):
    return json.dumps({k: v for k, v in h.items() if k != "SOPInstanceUID"}, sort_keys=True)


def _field_diff(a, b):
    keys = {k for h in a + b for k in h} - {"SOPInstanceUID"}
    return {k for k in keys
            if sorted(json.dumps(h.get(k)) for h in a) != sorted(json.dumps(h.get(k)) for h in b)}


def _seeds(k, salt):
    return [1] + random.Random(7800 + salt).sample(range(2, 100000), k - 1)


def problems(case):
    """Independent oracle: set of issue codes; empty means a valid synthetic series."""
    plan, hs = case.get("plan"), case.get("headers")
    if (not isinstance(plan, dict) or not isinstance(hs, list) or not hs
            or not all(isinstance(h, dict) for h in hs)):
        return {"shape"}
    out = set() if plan.get("count") == len(hs) else {"count"}
    for h in hs:
        if any(k not in h for k in (*FIXED, *UIDS, *GEOM)):
            out.add("missing_key")
        out |= {k for k, v in FIXED.items() if h.get(k) != v or isinstance(h.get(k), bool)}
        if any(h.get(k) != plan.get(k) for k in UIDS[:2]):
            out.add("plan_uid")
        if not all(_uid(h.get(k)) for k in UIDS):
            out.add("uid")
        ps = h.get("PixelSpacing")
        if not (_vec(ps, 2) and min(ps) > 0 and abs(ps[0] - ps[1]) > OTOL):
            out.add("pixel")  # contract requires positive anisotropic spacing
        if not all(type(h.get(k)) is int and h.get(k) > 0 for k in ("Rows", "Columns")):
            out.add("matrix")
        if not (_num(h.get("SliceThickness")) and h.get("SliceThickness") > 0):
            out.add("thick")
        if not (_vec(h.get("ImageOrientationPatient"), 6) and _vec(h.get("ImagePositionPatient"), 3)):
            out.add("geom")
    for k in ("FrameOfReferenceUID", "PixelSpacing", "Rows", "Columns", "SliceThickness"):
        if len({json.dumps(h.get(k)) for h in hs}) > 1:
            out.add("mixed_" + k)
    if len({json.dumps(h.get("SOPInstanceUID")) for h in hs}) != len(hs):
        out.add("dup_sop")
    if "geom" in out or len(hs) < 2:
        return out
    o = hs[0]["ImageOrientationPatient"]
    r, c, n = o[:3], o[3:], _normal(hs[0])
    if abs(_dot(r, r) - 1) > OTOL or abs(_dot(c, c) - 1) > OTOL or abs(_dot(r, c)) > OTOL:
        out.add("ortho")
    if sum(abs(x) > 1e-3 for x in n) < 2:
        out.add("untilted")
    if any(max(abs(a - b) for a, b in zip(h["ImageOrientationPatient"], o)) > OTOL for h in hs):
        out.add("orient")
    d = [_dot(h["ImagePositionPatient"], n) for h in hs]
    res = [[p - t * q for p, q in zip(h["ImagePositionPatient"], n)] for h, t in zip(hs, d)]
    if any(max(abs(a - b) for a, b in zip(v, res[0])) > GTOL for v in res):
        out.add("offaxis")
    s = sorted(d)
    gaps = [b - a for a, b in zip(s, s[1:])]
    if min(gaps) <= GTOL:
        out.add("dup_pos")
    elif max(gaps) - min(gaps) > GTOL:
        out.add("gaps")
    return out


def _mutate(c, label):
    """One-change negative applied to a deep-copied valid case; returns expected code."""
    hs = c["headers"]
    h = hs[len(hs) // 2]
    o = h["ImageOrientationPatient"]
    if label == "slide":
        h["ImagePositionPatient"] = [p + 2.5 * q for p, q in zip(h["ImagePositionPatient"], o[:3])]
        return "offaxis"
    if label == "drop":
        hs.pop(0)
        return "count"
    if label == "dup":
        h["SOPInstanceUID"] = hs[0]["SOPInstanceUID"]
        return "dup_sop"
    if label == "swap":
        h["ImageOrientationPatient"] = o[3:] + o[:3]
        return "orient"
    if label == "pixel":
        h["PixelSpacing"] = [h["PixelSpacing"][0] * 1.5, h["PixelSpacing"][1]]
        return "mixed_PixelSpacing"
    if label == "iso":
        for x in hs:
            x["PixelSpacing"] = [0.7, 0.7]
        return "pixel"
    field, value = {"frames": ("NumberOfFrames", 2), "age": ("PatientAge", "045M"),
                    "slope": ("RescaleSlope", 0), "for": ("FrameOfReferenceUID", "9.9.9")}[label]
    h[field] = value
    return "mixed_FrameOfReferenceUID" if field == "FrameOfReferenceUID" else field


class AS029ControlTests(unittest.TestCase):
    def test_baseline_passes_across_seeds(self):
        for s in _seeds(24, 1):
            c = subject.make_case(seed=s)
            self.assertEqual(set(c), {"plan", "headers", "expected_pass"}, f"keys s{s}")
            self.assertIs(c["expected_pass"], True, f"pass s{s}")
            self.assertEqual(len(c["headers"]), 12, f"len s{s}")
            self.assertEqual(problems(c), set(), f"oracle s{s}")

    def test_default_reproducible_no_leak_rng_untouched(self):
        self.assertEqual(subject.make_case(), subject.make_case(fault=None, seed=1), "default")
        for f in (None,) + FAULTS:
            for s in (1, 29):
                state = random.getstate()
                a = subject.make_case(fault=f, seed=s)
                self.assertEqual(random.getstate(), state, f"global rng {f}/s{s}")
                snap = copy.deepcopy(a)
                a["headers"].clear()
                a["plan"]["count"] = -1
                self.assertEqual(subject.make_case(fault=f, seed=s), snap, f"leak {f}/s{s}")

    def test_invalid_inputs_rejected(self):
        # Exception type is unspecified by the contract; bool/None seeds are left untested.
        for bad in ("bogus", "Shift ", 3):
            self.assertRaises(Exception, subject.make_case, fault=bad, seed=1)
        for bad in ("1", 1.5, [1]):
            self.assertRaises(Exception, subject.make_case, fault=None, seed=bad)

    def test_order_is_seed_dependent_geometry_is_not_order_dependent(self):
        sigs = set()
        for s in _seeds(16, 2):
            hs = subject.make_case(seed=s)["headers"]
            n = _normal(hs[0])
            d = [_dot(h["ImagePositionPatient"], n) for h in hs]
            sigs.add(tuple(sorted(range(len(d)), key=d.__getitem__)))
        ident = tuple(range(12))
        self.assertGreater(len(sigs), 1, "order identical across 16 seeds")
        self.assertTrue(sigs - {ident, ident[::-1]}, "never shuffled across 16 seeds")
        rng = random.Random(78)
        for f in (None, "shift", "scout", "missing"):
            c = subject.make_case(fault=f, seed=5)
            ref = problems(c)
            for i in range(4):
                p = copy.deepcopy(c)
                rng.shuffle(p["headers"])
                self.assertEqual(problems(p), ref, f"perm {f}/{i}")


class AS029OracleNegativeTests(unittest.TestCase):
    def test_one_change_negatives_detected(self):
        labels = ("slide", "drop", "dup", "swap", "pixel", "iso", "frames", "age", "slope", "for")
        for s in _seeds(4, 3):
            base = subject.make_case(seed=s)
            for lab in labels:
                c = copy.deepcopy(base)
                code = _mutate(c, lab)
                self.assertIn(code, problems(c), f"neg {lab}/s{s}")


class AS029FaultTests(unittest.TestCase):
    def test_each_fault_flagged_with_signature(self):
        for f in FAULTS:
            for s in _seeds(8, 4):
                c, tag = subject.make_case(fault=f, seed=s), f"{f}/s{s}"
                self.assertIsInstance(c["expected_pass"], bool, tag)
                if f != "unknown_age":  # age-only fault might be treated as a warning
                    self.assertIs(c["expected_pass"], False, tag)
                self.assertTrue(problems(c) & SIGNATURE[f], f"signature {tag}")

    def test_one_change_against_same_seed_baseline(self):
        for f, allowed in ONE_CHANGE.items():
            for s in _seeds(6, 5):
                base, bad, tag = subject.make_case(seed=s), subject.make_case(fault=f, seed=s), f"{f}/s{s}"
                self.assertEqual(bad["plan"], base["plan"], f"plan {tag}")
                self.assertEqual(len(bad["headers"]), len(base["headers"]), f"len {tag}")
                diff = _field_diff(base["headers"], bad["headers"])
                self.assertTrue(diff, f"nodiff {tag}")
                self.assertLessEqual(diff, allowed, f"extra {tag} {sorted(diff - allowed)}")

    def test_missing_is_single_removal(self):
        for s in _seeds(6, 6):
            bh = subject.make_case(seed=s)["headers"]
            fh = subject.make_case(fault="missing", seed=s)["headers"]
            if len(fh) == len(bh) - 1:  # reading 1: one slice removed, the rest untouched
                extra = Counter(_canon(h) for h in fh) - Counter(_canon(h) for h in bh)
                self.assertFalse(extra, f"altered s{s}")
            else:  # reading 2: one required attribute dropped from exactly one header
                self.assertEqual(len(fh), len(bh), f"len s{s}")
                lacking = sum(any(k not in h for k in (*FIXED, *UIDS, *GEOM)) for h in fh)
                self.assertEqual(lacking, 1, f"lacking s{s}")