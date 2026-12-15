"""AS-088 integration rehearsal: mask grid provenance (subject19 + subject22).

Handoff assumptions: the PM injects reviewed globals subject19 (make_affine) and
subject22 (compare_masks). Grid shape or affine mismatch raises ValueError with
a fixed code. Both masks share one voxel byte order. Synthetic data only.
Unproved: that equal affines denote the same acquisition (provenance beyond the
affine), that shape axis order matches make_affine's column/row/slice
convention, bounded memory, and any numeric or clinical accuracy.
"""

import copy
import itertools
import math
import random
import unittest

AXIAL = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
ROT90 = (0.0, 1.0, 0.0, -1.0, 0.0, 0.0)
ORIGIN = (-12.5, 30.0, 7.25)
SHAPE = (4, 3, 2)
VOXELS = 24


def _mask_bytes():
    """Deterministic nonempty, non-full binary mask, one byte per voxel."""
    return bytes(1 if (i * 7 + 3) % 5 < 2 else 0 for i in range(VOXELS))


def _grid(orientation=AXIAL, origin=ORIGIN, spacing=(1.0, 1.0), step=1.0,
          shape=SHAPE):
    affine = subject19.make_affine(list(orientation), list(origin),
                                   list(spacing), step)
    return {"shape": list(shape), "affine": affine}


def _chunks(data, sizes):
    """One-shot iterator of non-empty bytes chunks, cycling through sizes."""
    pieces, pos = [], 0
    for size in itertools.cycle(sizes):
        if pos >= len(data):
            break
        pieces.append(bytes(data[pos:pos + size]))
        pos += size
    return iter(pieces)


def _random_sizes(seed):
    rng = random.Random(seed)
    return tuple(rng.randint(1, 6) for _ in range(5))


PARTITIONS = (
    ((1,), (VOXELS,)),
    ((5,), (3, 7)),
    ((VOXELS,), (2,)),
    (_random_sizes(88), _random_sizes(89)),
)


class MaskGridProvenanceTest(unittest.TestCase):

    def _compare(self, grid_a, grid_b, left_sizes, right_sizes, left=None,
                 right=None):
        left = _mask_bytes() if left is None else left
        right = _mask_bytes() if right is None else right
        return subject22.compare_masks(_chunks(left, left_sizes),
                                       _chunks(right, right_sizes),
                                       grid_a, grid_b)

    def _assert_rejected(self, grid_a, grid_b):
        """Identical voxel arrays; rejection must come from the grids alone."""
        codes = []
        for left_sizes, right_sizes in PARTITIONS:
            for a, b in ((grid_a, grid_b), (grid_b, grid_a)):
                with self.subTest(left=left_sizes, right=right_sizes):
                    with self.assertRaises(ValueError) as ctx:
                        self._compare(a, b, left_sizes, right_sizes)
                    codes.append(str(ctx.exception))
        return codes

    def _assert_affine_variants_rejected(self, variants):
        base = _grid()
        codes = []
        for variant in variants:
            self.assertNotEqual(base["affine"], variant["affine"],
                                "precondition: fixture grids must differ")
            self.assertEqual(base["shape"], variant["shape"])
            codes.extend(self._assert_rejected(base, variant))
        self.assertEqual(len(set(codes)), 1,
                         "rejection code should be fixed, not value-derived")

    def test_same_grid_overlap_passes_across_partitions(self):
        grid_a, grid_b = _grid(), _grid()
        self.assertEqual(grid_a["affine"], grid_b["affine"])
        self.assertEqual(grid_a["affine"][3], [0, 0, 0, 1])
        ones = sum(_mask_bytes())
        for left_sizes, right_sizes in PARTITIONS:
            with self.subTest(left=left_sizes, right=right_sizes):
                snap_a, snap_b = copy.deepcopy(grid_a), copy.deepcopy(grid_b)
                result = self._compare(grid_a, grid_b, left_sizes, right_sizes)
                self.assertEqual(result["n_left"], ones)
                self.assertEqual(result["n_right"], ones)
                self.assertEqual(result["intersection"], ones)
                self.assertEqual(result["dice"], 1.0)
                self.assertIs(result["passed"], True)
                self.assertEqual((grid_a, grid_b), (snap_a, snap_b))

    def test_single_voxel_disagreement_fails_identically_per_partition(self):
        left = _mask_bytes()
        flip = left.index(0)
        right = left[:flip] + b"\x01" + left[flip + 1:]
        ones = sum(left)
        results = []
        for left_sizes, right_sizes in PARTITIONS:
            with self.subTest(left=left_sizes, right=right_sizes):
                result = self._compare(_grid(), _grid(), left_sizes,
                                       right_sizes, left, right)
                self.assertEqual(result["intersection"], ones)
                self.assertEqual(result["n_right"], ones + 1)
                self.assertTrue(
                    math.isclose(result["dice"], 2 * ones / (2 * ones + 1)))
                self.assertIs(result["passed"], False)
                results.append(result)
        self.assertTrue(all(r == results[0] for r in results))

    def test_offset_grids_rejected_with_matching_voxels(self):
        variants = [
            _grid(origin=(ORIGIN[0] + 0.5, ORIGIN[1], ORIGIN[2])),
            _grid(origin=(ORIGIN[0], ORIGIN[1], ORIGIN[2] + 2.0)),
            _grid(origin=(ORIGIN[0], ORIGIN[1] + 1e-6, ORIGIN[2])),
        ]
        self._assert_affine_variants_rejected(variants)

    def test_rotated_grids_rejected_with_matching_voxels(self):
        c, s = math.cos(0.01), math.sin(0.01)
        variants = [
            _grid(orientation=ROT90),
            _grid(orientation=(c, s, 0.0, -s, c, 0.0)),
        ]
        self._assert_affine_variants_rejected(variants)

    def test_anisotropic_grids_rejected_with_matching_voxels(self):
        variants = [
            _grid(spacing=(1.0, 0.5)),
            _grid(spacing=(0.5, 1.0)),
            _grid(step=2.0),
        ]
        self._assert_affine_variants_rejected(variants)

    def test_same_affine_different_shape_same_voxel_count_rejected(self):
        grid_a = _grid()
        grid_b = _grid(shape=(2, 3, 4))
        self.assertEqual(grid_a["affine"], grid_b["affine"])
        self._assert_rejected(grid_a, grid_b)

    def test_provenance_beyond_affine_is_not_expressible(self):
        # Same geometry can come from unrelated sources. Identity must be checked separately.
        a,b = dict(_grid(),source="A"),dict(_grid(),source="B")
        data = _mask_bytes()
        result = subject22.compare_masks(_chunks(data,[4]),_chunks(data,[6]),a,b)
        self.assertTrue(result["passed"])
        self.assertNotEqual(a["source"],b["source"])
