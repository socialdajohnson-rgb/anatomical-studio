"""Offline intake rehearsal: synthetic CT series case generator (AS-029).

Public pilot readiness component. ``make_case`` builds one fabricated,
in-memory description of a CT image series. An intake validator can be
rehearsed against it: a structurally valid case, or a case carrying exactly
one deliberate fault.

Return value
------------
``make_case(fault=None, seed=1)`` returns a dict with exactly three keys:

* ``plan``: ``{"StudyInstanceUID", "SeriesInstanceUID", "count"}``
* ``headers``: list of per-slice dicts keyed by DICOM attribute keywords
* ``expected_pass``: ``True`` for the valid case, ``False`` for any fault

Valid case geometry
-------------------
* 12 slices, uniformly spaced along a tilted unit normal. The normal is not
  axis aligned. The header list is shuffled so that it is never in
  geometric order.
* The row and column direction cosines are orthonormal. They are built as
  the first two columns of a proper rotation Ry(b) @ Rx(a), so the slice
  normal equals row x column.
* PixelSpacing is anisotropic (row spacing differs from column spacing).
  SliceThickness equals the inter-slice spacing.

Faults (exactly one changed aspect per case)
--------------------------------------------
Unless noted otherwise, a single interior slice is the target. Interior
means neither geometric end. The seeded generator chooses which slice.

* ``"missing"``: that slice's header is removed. ``plan.count`` stays 12.
* ``"duplicate"``: that slice's SOPInstanceUID is set equal to the
  SOPInstanceUID of another slice in the series.
* ``"mixed_frame"``: that slice gets a different FrameOfReferenceUID.
* ``"scout"``: that slice's ImageOrientationPatient is replaced with an
  orthogonal plane (row, normal), as a localizer would have.
* ``"shift"``: that slice's ImagePositionPatient is displaced by half the
  slice spacing along the normal. This breaks uniform spacing.
* ``"inconsistent_spacing"``: that slice's PixelSpacing differs.
* ``"unknown_age"``: PatientAge is set to the empty string on every
  header, because age is a patient-level attribute. This is the only
  series-wide fault.
* ``"zero_scale"``: that slice's RescaleSlope is 0.
* ``"multiframe"``: that slice's NumberOfFrames is 2.

Every attribute that the fault does not name is identical to the valid
case with the same seed.

Determinism and isolation
-------------------------
All randomness comes from a private ``random.Random(seed)`` instance. The
global ``random`` state is never read or modified. Every call builds fresh
objects, so mutating one returned case cannot affect any other case. The
fault target is drawn only after the base series is complete, so a faulted
case and the valid case with the same seed share an identical baseline.

Limitations
-----------
* No pixel data, no DICOM file encoding, no value representations (VRs)
  and no string formatting of decimal values. Numbers are plain Python
  ints and floats, and floats are not rounded to DICOM DS precision.
* Only the listed attributes are present. Real series carry many more
  attributes, such as ImageType, which a real scout would set to
  LOCALIZER.
* "Unknown age" is modelled as an empty string. Other real-world forms,
  such as an absent attribute or malformed strings, are not generated.
* Each case contains at most one fault. Combined faults, multiple series,
  gantry tilt and variable-thickness acquisitions are out of scope.
* All UIDs are obviously synthetic tokens under the made-up prefix
  ``9.999.29``. They are not registered roots and must never be treated
  as real identifiers.
* All values are fabricated. Nothing here is clinical guidance or patient
  data, and the module has no file, network or console side effects.
* The embedded self-tests check this generator's own contract only. The
  independent acceptance tests are held by the manager. The self-tests are
  defined but not executed here.
"""

from __future__ import annotations

import math
import random
import unittest

__all__ = ["FAULTS", "SLICE_COUNT", "make_case"]

SLICE_COUNT = 12

FAULTS = (
    "missing",
    "duplicate",
    "mixed_frame",
    "scout",
    "shift",
    "inconsistent_spacing",
    "unknown_age",
    "zero_scale",
    "multiframe",
)

_UID_PREFIX = "9.999.29"
_SEED_MAX = 2**32 - 1


def _validate(fault, seed):
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seed must be an int")
    if not 0 <= seed <= _SEED_MAX:
        raise ValueError("seed must be in [0, 2**32 - 1]")
    if fault is not None:
        if not isinstance(fault, str):
            raise TypeError("fault must be None or a str")
        if fault not in FAULTS:
            raise ValueError("unknown fault: %r" % (fault,))


def _axes(a_deg, b_deg):
    """Return (row, col, normal) as columns of Ry(b) @ Rx(a)."""
    a = math.radians(a_deg)
    b = math.radians(b_deg)
    ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    row = [cb, 0.0, -sb]
    col = [sb * sa, ca, cb * sa]
    normal = [sb * ca, -sa, cb * ca]
    return row, col, normal


def _build_valid(rng, seed):
    root = "%s.%d" % (_UID_PREFIX, seed)
    study_uid = root + ".1"
    series_uid = root + ".2"
    frame_uid = root + ".3"

    tilt_a = rng.uniform(10.0, 25.0)
    tilt_b = rng.uniform(5.0, 20.0)
    row, col, normal = _axes(tilt_a, tilt_b)
    origin = [round(rng.uniform(-200.0, -100.0), 1),
              round(rng.uniform(-200.0, -100.0), 1),
              round(rng.uniform(-50.0, 50.0), 1)]
    spacing = rng.choice((1.25, 2.5, 3.0))
    pixel_spacing = [0.68, 0.82]

    order = list(range(SLICE_COUNT))
    rng.shuffle(order)
    if order == sorted(order):
        # Guarantee the list is never presented in geometric order.
        order = order[1:] + order[:1]

    headers = []
    for k in order:
        position = [origin[i] + k * spacing * normal[i] for i in range(3)]
        headers.append({
            "StudyInstanceUID": study_uid,
            "SeriesInstanceUID": series_uid,
            "FrameOfReferenceUID": frame_uid,
            "SOPInstanceUID": "%s.4.%d" % (root, k + 1),
            "Modality": "CT",
            "ImagePositionPatient": position,
            "ImageOrientationPatient": list(row) + list(col),
            "PixelSpacing": list(pixel_spacing),
            "Rows": 512,
            "Columns": 384,
            "PatientAge": "045Y",
            "SliceThickness": spacing,
            "BitsAllocated": 16,
            "BitsStored": 12,
            "HighBit": 11,
            "PixelRepresentation": 1,
            "SamplesPerPixel": 1,
            "NumberOfFrames": 1,
            "PhotometricInterpretation": "MONOCHROME2",
            "RescaleSlope": 1,
            "RescaleIntercept": -1024,
            "TransferSyntaxUID": "1.2.840.10008.1.2.1",
        })

    plan = {
        "StudyInstanceUID": study_uid,
        "SeriesInstanceUID": series_uid,
        "count": SLICE_COUNT,
    }
    geometry = {"row": row, "normal": normal, "spacing": spacing,
                "order": order, "root": root}
    return plan, headers, geometry


def _apply_fault(fault, rng, headers, geometry):
    if fault == "unknown_age":
        for header in headers:
            header["PatientAge"] = ""
        return headers

    target_k = rng.randint(1, SLICE_COUNT - 2)
    idx = geometry["order"].index(target_k)
    target = headers[idx]

    if fault == "missing":
        return headers[:idx] + headers[idx + 1:]
    if fault == "duplicate":
        other = (idx + 1) % len(headers)
        target["SOPInstanceUID"] = headers[other]["SOPInstanceUID"]
    elif fault == "mixed_frame":
        target["FrameOfReferenceUID"] = geometry["root"] + ".5"
    elif fault == "scout":
        target["ImageOrientationPatient"] = (
            list(geometry["row"]) + list(geometry["normal"]))
    elif fault == "shift":
        delta = 0.5 * geometry["spacing"]
        target["ImagePositionPatient"] = [
            p + delta * n for p, n in
            zip(target["ImagePositionPatient"], geometry["normal"])]
    elif fault == "inconsistent_spacing":
        target["PixelSpacing"] = [0.75, 0.82]
    elif fault == "zero_scale":
        target["RescaleSlope"] = 0
    elif fault == "multiframe":
        target["NumberOfFrames"] = 2
    return headers


def make_case(fault=None, seed=1):
    """Return a fabricated intake case: {plan, headers, expected_pass}."""
    _validate(fault, seed)
    rng = random.Random(seed)
    plan, headers, geometry = _build_valid(rng, seed)
    if fault is not None:
        headers = _apply_fault(fault, rng, headers, geometry)
    return {"plan": plan, "headers": headers, "expected_pass": fault is None}


# ---------------------------------------------------------------------------
# Self-tests (isolated; execution is left to the manager).
# ---------------------------------------------------------------------------

def _dot(u, v):
    return sum(a * b for a, b in zip(u, v))


def _cross(u, v):
    return [u[1] * v[2] - u[2] * v[1],
            u[2] * v[0] - u[0] * v[2],
            u[0] * v[1] - u[1] * v[0]]


def _diffs(base_headers, other_headers):
    return [(i, key)
            for i, (a, b) in enumerate(zip(base_headers, other_headers))
            for key in sorted(set(a) | set(b))
            if a.get(key) != b.get(key)]


class SyntheticCaseSelfTest(unittest.TestCase):
    SINGLE_FIELD = {
        "duplicate": "SOPInstanceUID",
        "mixed_frame": "FrameOfReferenceUID",
        "scout": "ImageOrientationPatient",
        "shift": "ImagePositionPatient",
        "inconsistent_spacing": "PixelSpacing",
        "zero_scale": "RescaleSlope",
        "multiframe": "NumberOfFrames",
    }

    def test_validation(self):
        for bad_seed in (True, 1.0, "1", None, -1, 2**32):
            with self.assertRaises((TypeError, ValueError)):
                make_case(seed=bad_seed)
        with self.assertRaises(ValueError):
            make_case(fault="not_a_fault")
        with self.assertRaises(TypeError):
            make_case(fault=3)

    def test_reproducible(self):
        for fault in (None,) + FAULTS:
            self.assertEqual(make_case(fault, 7), make_case(fault, 7))
        self.assertNotEqual(make_case(seed=7), make_case(seed=8))

    def test_no_global_rng_use(self):
        random.seed(12345)
        before = random.getstate()
        for fault in (None,) + FAULTS:
            make_case(fault, 3)
        self.assertEqual(before, random.getstate())

    def test_no_state_leakage_between_calls(self):
        first = make_case(seed=5)
        first["plan"]["count"] = 0
        first["headers"][0]["PixelSpacing"][0] = 99.0
        first["headers"][0]["ImagePositionPatient"][0] = 99.0
        first["headers"].pop()
        second = make_case(seed=5)
        self.assertEqual(second["plan"]["count"], SLICE_COUNT)
        self.assertEqual(len(second["headers"]), SLICE_COUNT)
        self.assertNotEqual(second["headers"][0]["PixelSpacing"][0], 99.0)

    def test_no_shared_lists_within_case(self):
        headers = make_case(seed=2)["headers"]
        headers[0]["PixelSpacing"][0] = 99.0
        headers[0]["ImageOrientationPatient"][0] = 99.0
        self.assertNotEqual(headers[1]["PixelSpacing"][0], 99.0)
        self.assertNotEqual(headers[1]["ImageOrientationPatient"][0], 99.0)

    def test_valid_case_structure(self):
        for seed in (0, 1, 2, 42):
            case = make_case(seed=seed)
            self.assertEqual(set(case), {"plan", "headers", "expected_pass"})
            self.assertIs(case["expected_pass"], True)
            plan, headers = case["plan"], case["headers"]
            self.assertEqual(set(plan), {"StudyInstanceUID",
                                         "SeriesInstanceUID", "count"})
            self.assertEqual(plan["count"], SLICE_COUNT)
            self.assertEqual(len(headers), SLICE_COUNT)
            sops = [h["SOPInstanceUID"] for h in headers]
            self.assertEqual(len(set(sops)), SLICE_COUNT)
            for h in headers:
                self.assertEqual(h["StudyInstanceUID"],
                                 plan["StudyInstanceUID"])
                self.assertEqual(h["SeriesInstanceUID"],
                                 plan["SeriesInstanceUID"])
                self.assertTrue(h["SOPInstanceUID"].startswith(_UID_PREFIX))
                self.assertEqual(h["Modality"], "CT")
                self.assertEqual(h["PatientAge"], "045Y")
                self.assertIs(type(h["Rows"]), int)
                self.assertIs(type(h["Columns"]), int)
                self.assertEqual(
                    (h["BitsAllocated"], h["BitsStored"], h["HighBit"],
                     h["PixelRepresentation"], h["SamplesPerPixel"],
                     h["NumberOfFrames"], h["RescaleSlope"],
                     h["RescaleIntercept"]),
                    (16, 12, 11, 1, 1, 1, 1, -1024))
                self.assertEqual(h["PhotometricInterpretation"],
                                 "MONOCHROME2")
                self.assertEqual(h["TransferSyntaxUID"],
                                 "1.2.840.10008.1.2.1")
            self.assertEqual(len({h["FrameOfReferenceUID"]
                                  for h in headers}), 1)

    def test_valid_geometry(self):
        for seed in (0, 1, 2, 42):
            headers = make_case(seed=seed)["headers"]
            iop = headers[0]["ImageOrientationPatient"]
            row, col = iop[:3], iop[3:]
            self.assertAlmostEqual(_dot(row, row), 1.0, places=12)
            self.assertAlmostEqual(_dot(col, col), 1.0, places=12)
            self.assertAlmostEqual(_dot(row, col), 0.0, places=12)
            normal = _cross(row, col)
            self.assertGreaterEqual(
                sum(1 for c in normal if abs(c) > 1e-3), 2)
            self.assertTrue(all(abs(c) < 0.999 for c in normal))
            ps = headers[0]["PixelSpacing"]
            self.assertNotEqual(ps[0], ps[1])
            proj = [_dot(h["ImagePositionPatient"], normal) for h in headers]
            self.assertNotEqual(proj, sorted(proj))
            ordered = sorted(proj)
            gaps = [b - a for a, b in zip(ordered, ordered[1:])]
            for g in gaps:
                self.assertAlmostEqual(g, headers[0]["SliceThickness"],
                                       places=9)
            origin_h = min(headers, key=lambda h: _dot(
                h["ImagePositionPatient"], normal))
            for h in headers:
                off = [p - o for p, o in zip(h["ImagePositionPatient"],
                                             origin_h["ImagePositionPatient"])]
                self.assertAlmostEqual(_dot(off, row), 0.0, places=9)
                self.assertAlmostEqual(_dot(off, col), 0.0, places=9)

    def test_faults_expected_fail_and_plan_unchanged(self):
        for seed in (1, 9):
            valid = make_case(seed=seed)
            for fault in FAULTS:
                case = make_case(fault, seed)
                self.assertIs(case["expected_pass"], False)
                self.assertEqual(case["plan"], valid["plan"])

    def test_single_field_faults_change_exactly_one_value(self):
        for seed in (1, 9, 123):
            valid = make_case(seed=seed)["headers"]
            for fault, key in self.SINGLE_FIELD.items():
                faulted = make_case(fault, seed)["headers"]
                self.assertEqual(len(faulted), SLICE_COUNT)
                d = _diffs(valid, faulted)
                self.assertEqual(len(d), 1, (fault, d))
                self.assertEqual(d[0][1], key)

    def test_fault_semantics(self):
        seed = 4
        valid = make_case(seed=seed)["headers"]
        iop = valid[0]["ImageOrientationPatient"]
        normal = _cross(iop[:3], iop[3:])

        dup = make_case("duplicate", seed)["headers"]
        self.assertEqual(len({h["SOPInstanceUID"] for h in dup}),
                         SLICE_COUNT - 1)

        mixed = make_case("mixed_frame", seed)["headers"]
        self.assertEqual(len({h["FrameOfReferenceUID"] for h in mixed}), 2)

        scout = make_case("scout", seed)["headers"]
        (i, _), = _diffs(valid, scout)
        s_iop = scout[i]["ImageOrientationPatient"]
        self.assertAlmostEqual(_dot(s_iop[:3], s_iop[3:]), 0.0, places=12)
        self.assertAlmostEqual(
            abs(_dot(_cross(s_iop[:3], s_iop[3:]), normal)), 0.0, places=12)

        shift = make_case("shift", seed)["headers"]
        proj = sorted(_dot(h["ImagePositionPatient"], normal) for h in shift)
        gaps = [b - a for a, b in zip(proj, proj[1:])]
        self.assertGreater(max(gaps) - min(gaps), 1e-6)

        spacing = make_case("inconsistent_spacing", seed)["headers"]
        self.assertEqual(len({tuple(h["PixelSpacing"]) for h in spacing}), 2)

        self.assertEqual(sum(h["RescaleSlope"] == 0 for h in
                             make_case("zero_scale", seed)["headers"]), 1)
        self.assertEqual(sum(h["NumberOfFrames"] != 1 for h in
                             make_case("multiframe", seed)["headers"]), 1)

    def test_unknown_age_changes_only_age_on_every_header(self):
        for seed in (1, 9):
            valid = make_case(seed=seed)["headers"]
            faulted = make_case("unknown_age", seed)["headers"]
            d = _diffs(valid, faulted)
            self.assertEqual(len(d), SLICE_COUNT)
            self.assertEqual({k for _, k in d}, {"PatientAge"})
            self.assertTrue(all(h["PatientAge"] == "" for h in faulted))

    def test_missing_removes_one_interior_header_only(self):
        for seed in (1, 9, 123):
            valid = make_case(seed=seed)["headers"]
            faulted = make_case("missing", seed)["headers"]
            self.assertEqual(len(faulted), SLICE_COUNT - 1)
            remaining = list(valid)
            for h in faulted:
                self.assertIn(h, remaining)
                remaining.remove(h)
            self.assertEqual(len(remaining), 1)
            iop = valid[0]["ImageOrientationPatient"]
            normal = _cross(iop[:3], iop[3:])
            proj = sorted(_dot(h["ImagePositionPatient"], normal)
                          for h in valid)
            gone = _dot(remaining[0]["ImagePositionPatient"], normal)
            self.assertGreater(gone, proj[0] + 1e-9)
            self.assertLess(gone, proj[-1] - 1e-9)