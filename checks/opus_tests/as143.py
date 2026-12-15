"""AS-143 integration rehearsal: subject112.order_slices, then subject113.rescale_bounds on
complete synthetic records reordered together. Handoff assumptions (Adapter, pending PM
review): results are dicts using Adapter field names or same-length positional tuples;
indices refer to input positions; median step may be signed; each function receives only
its own keys; only ValueError is asserted, codes unspecified. Unproved: exact error codes,
float32 boundary rounding, residual definition, and per-position pairing through
rescale_bounds, whose union output is order-invariant (expectedFailure spec gap)."""
import copy
import math
import random
import unittest

F32_MAX = 3.4028234663852886e38
ROW = (0.6, 0.8, 0.0)
COL = (-0.48, 0.36, 0.8)
NORMAL = (0.64, -0.48, 0.6)  # ROW x COL, derived by hand, unit length
ORIGIN = (10.0, -20.0, 30.0)
STEP = 2.5
# Per planned position: (BitsStored, PixelRepresentation, RescaleSlope, RescaleIntercept).
# Positions 0 and 3 share a transform pair on purpose; extrema come from different positions.
PLAN = (
    (12, 0, 1.0, -1024.0),
    (16, 1, 0.5, -10.0),
    (16, 0, 0.75, 5.0),
    (12, 0, 1.0, -1024.0),
    (10, 1, 40.0, 100.0),
)


class Adapter:
    """Unspecified schema choices, isolated for PM review. Not an implementation."""
    GEOM_KEYS = ("ImageOrientationPatient", "ImagePositionPatient", "PixelSpacing")
    RESCALE_KEYS = ("BitsStored", "PixelRepresentation", "RescaleSlope", "RescaleIntercept")
    ORDER_FIELDS = ("indices", "median_step", "max_residual")
    BOUNDS_FIELDS = ("minimum", "maximum", "distinct_pairs", "fits_float32")

    @staticmethod
    def _fields(result, names):
        if isinstance(result, dict):
            return tuple(result[n] for n in names)
        result = tuple(result)
        if len(result) != len(names):
            raise AssertionError("unexpected result shape: %r" % (result,))
        return result

    @classmethod
    def order(cls, records):
        heads = [{k: copy.deepcopy(r[k]) for k in cls.GEOM_KEYS} for r in records]
        return cls._fields(subject112.order_slices(heads), cls.ORDER_FIELDS)  # noqa: F821

    @classmethod
    def bounds(cls, records):
        heads = [{k: copy.deepcopy(r[k]) for k in cls.RESCALE_KEYS} for r in records]
        return cls._fields(subject113.rescale_bounds(heads), cls.BOUNDS_FIELDS)  # noqa: F821


def make_stack(plan=PLAN, direction=1, shuffle=True, seed=7):
    """Return (records, perm, offsets); records[i] is planned position perm[i]."""
    offsets = [direction * k * STEP for k in range(len(plan))]
    planned = []
    for k, (bits, rep, slope, icpt) in enumerate(plan):
        pos = [o + offsets[k] * n for o, n in zip(ORIGIN, NORMAL)]
        planned.append({
            "ImageOrientationPatient": list(ROW + COL), "ImagePositionPatient": pos,
            "PixelSpacing": [0.7, 0.7], "BitsStored": bits, "PixelRepresentation": rep,
            "RescaleSlope": slope, "RescaleIntercept": icpt})
    perm = list(range(len(plan)))
    if shuffle:
        random.Random(seed).shuffle(perm)
    return [copy.deepcopy(planned[p]) for p in perm], perm, offsets


def stored_range(bits, rep):
    return (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if rep else (0, (1 << bits) - 1)


def direct_bounds(plan):
    ends = []
    for bits, rep, slope, icpt in plan:
        lo, hi = stored_range(bits, rep)
        ends += [slope * lo + icpt, slope * hi + icpt]
    pairs = len({(s, i) for _, _, s, i in plan})
    return min(ends), max(ends), pairs, all(abs(e) <= F32_MAX for e in ends)


def project(record):
    return sum(p * n for p, n in zip(record["ImagePositionPatient"], NORMAL))


def transform_of(record):
    return tuple(record[k] for k in Adapter.RESCALE_KEYS)


class PerSliceScaleAfterReordering(unittest.TestCase):

    def assertBounds(self, got, expected):
        lo, hi, pairs, fits = got
        self.assertTrue(math.isclose(lo, expected[0], rel_tol=1e-12), (lo, expected[0]))
        self.assertTrue(math.isclose(hi, expected[1], rel_tol=1e-12), (hi, expected[1]))
        self.assertEqual(pairs, expected[2])
        self.assertIs(bool(fits), expected[3])

    def run_pipeline(self, direction):
        records, perm, offsets = make_stack(direction=direction)
        idx, step, resid = Adapter.order(records)
        expected_idx = sorted(range(len(records)), key=lambda i: offsets[perm[i]])
        self.assertEqual(list(idx), expected_idx)
        self.assertTrue(math.isclose(abs(step), STEP, rel_tol=1e-9, abs_tol=1e-6), step)
        self.assertLessEqual(abs(resid), 1e-6)
        ordered = [records[i] for i in idx]
        proj = [project(r) for r in ordered]
        self.assertTrue(all(a < b for a, b in zip(proj, proj[1:])), proj)
        return ordered

    def test_shuffled_oblique_stack_pairs_each_position_with_its_transform(self):
        ordered = self.run_pipeline(direction=1)
        self.assertEqual([transform_of(r) for r in ordered], list(PLAN))
        self.assertBounds(Adapter.bounds(ordered), direct_bounds(PLAN))

    def test_reversed_normal_reverses_position_pairing(self):
        ordered = self.run_pipeline(direction=-1)
        self.assertEqual([transform_of(r) for r in ordered], list(reversed(PLAN)))
        self.assertBounds(Adapter.bounds(ordered), direct_bounds(PLAN))

    def test_union_is_blind_to_wrong_position_pairing(self):
        """Documents the gap: swapping transforms between positions keeps the union.
        Only the test-side per-position check above can detect the mispairing."""
        ordered, _, _ = make_stack(shuffle=False)
        swapped = copy.deepcopy(ordered)
        for k in Adapter.RESCALE_KEYS:
            swapped[1][k], swapped[2][k] = swapped[2][k], swapped[1][k]
        self.assertNotEqual([transform_of(r) for r in swapped], list(PLAN))
        self.assertEqual(Adapter.bounds(swapped), Adapter.bounds(ordered))

    @unittest.expectedFailure
    def test_spec_gap_bounds_contract_exposes_per_position_pairing(self):
        """Spec gap: rescale_bounds reports only a union and a pair count, so a
        wrong position pairing cannot change its output under the AS-113 contract."""
        ordered, _, _ = make_stack(shuffle=False)
        swapped = copy.deepcopy(ordered)
        for k in Adapter.RESCALE_KEYS:
            swapped[1][k], swapped[2][k] = swapped[2][k], swapped[1][k]
        self.assertNotEqual(Adapter.bounds(swapped), Adapter.bounds(ordered))

    def test_geometry_defects_are_rejected_before_scaling(self):
        def drop_middle(recs, perm):
            return [r for r, p in zip(recs, perm) if p != 2]

        def duplicate(recs, perm):
            return recs + [copy.deepcopy(recs[0])]

        def uneven_spacing(recs, perm):
            recs[0]["PixelSpacing"] = [0.7, 0.8]
            return recs

        def skewed_orientation(recs, perm):
            for r in recs:
                r["ImageOrientationPatient"] = [0.6, 0.8, 0.0, 0.0, 0.0, 1.0001]
            return recs

        def bool_position(recs, perm):
            recs[1]["ImagePositionPatient"][0] = True
            return recs

        def too_few(recs, perm):
            return recs[:2]

        for mutate in (drop_middle, duplicate, uneven_spacing, skewed_orientation,
                       bool_position, too_few):
            with self.subTest(defect=mutate.__name__):
                records, perm, _ = make_stack()
                with self.assertRaises(ValueError):
                    Adapter.order(mutate(records, perm))

    def test_invalid_per_slice_transform_is_rejected_after_ordering(self):
        cases = (("RescaleSlope", True), ("RescaleSlope", 0.0), ("RescaleSlope", -1.0),
                 ("RescaleSlope", math.inf), ("RescaleIntercept", math.nan),
                 ("RescaleIntercept", -math.inf), ("BitsStored", 0), ("BitsStored", 17),
                 ("BitsStored", 12.0), ("PixelRepresentation", 2),
                 ("PixelRepresentation", False), ("RescaleSlope", 1e305))
        for key, value in cases:
            with self.subTest(key=key, value=value):
                ordered, _, _ = make_stack(shuffle=False)
                ordered[1][key] = value  # position 1: 16-bit signed, so 1e305 overflows
                with self.assertRaises(ValueError):
                    Adapter.bounds(ordered)

    def test_finite_result_outside_float32_is_reported_not_hidden(self):
        plan = list(PLAN)
        plan[2] = (16, 0, 1e35, -5.0)
        records, _, _ = make_stack(plan=tuple(plan))
        idx, _, _ = Adapter.order(records)
        ordered = [records[i] for i in idx]
        self.assertEqual([transform_of(r) for r in ordered], plan)
        expected = direct_bounds(plan)
        self.assertTrue(math.isfinite(expected[1]) and expected[1] > F32_MAX)
        self.assertBounds(Adapter.bounds(ordered), expected)