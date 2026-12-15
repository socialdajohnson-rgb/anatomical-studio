"""AS-148 integration rehearsal: navigation never supplies review evidence.

Handoff assumptions, collected in ADAPTER for PM review: subject114 and subject115
are injected globals. plane_samples returns per-plane index lists, either bare or
under "indices", and extents under "extents_mm". coverage returns {"state", "codes"}
or (state, codes). Flags are nested organ/view strings, and regions use the same
values. Slot "C" exists. Unproved: other slot names, the extent formula, the
even-center choice, and any direct density-to-coverage link, because coverage
accepts no samples.
"""
import copy
import math
import unittest

# --- Adapter: every unspecified schema choice lives here (PM review) ---------
ADAPTER = {
    "planes": {"axial": 0, "coronal": 1, "sagittal": 2},  # plane -> z,y,x axis
    "indices_key": "indices",          # used only if a plane maps to a dict
    "extents_key": "extents_mm",       # assumed top-level mapping plane -> mm
    "slot_c": "C",
    "slot_other": "A",                 # assumed non-C slot name (unverified)
    "organs": ("kidney_left", "kidney_right", "spleen"),
    "views": ("axial", "coronal", "sagittal"),
    "regions": ("chest", "abdomen", "pelvis"),  # assumed same 3-valued strings
    "chest_flag": "defacing_preserved_chest",
    "states": ("pending", "reject", "ready_for_manager"),
}
SAFE_CODE_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_.:-")
MARKER = "Injected Free Text <b>!"
SHAPES = ((2, 2, 2), (3, 5, 4), (7, 2, 9), (8192, 3, 2), (64, 65, 10))
SPACINGS = ((1.0, 1.0, 1.0), (2.5, 0.7, 0.7), (0.3, 4.0, 1.25),
            (1.0, 1.0, 1.0), (0.5, 0.5, 3.0))
LIMITS = (3, 4, 7, 64)


def nav(shape, spacing, limit):
    return subject114.plane_samples(shape, spacing, limit)  # noqa: F821


def indices_of(result, plane):
    value = result[plane]
    if isinstance(value, dict):
        value = value[ADAPTER["indices_key"]]
    return list(value)


def verdict(slot, flags):
    out = subject115.coverage(slot, flags)  # noqa: F821
    if isinstance(out, dict):
        return out["state"], list(out["codes"])
    state, codes = out
    return state, list(codes)


# --- Synthetic fixtures (rebuilt per call, so each test starts clean) --------
def record(view_value="complete", region_value="complete", chest=True):
    flags = {o: {v: view_value for v in ADAPTER["views"]}
             for o in ADAPTER["organs"]}
    flags.update({r: region_value for r in ADAPTER["regions"]})
    flags[ADAPTER["chest_flag"]] = chest
    return flags


def partial_record():
    flags = record()
    del flags["spleen"]["sagittal"]
    return flags


def unknown_organ_record():
    flags = record()
    flags["kidney_left"]["coronal"] = "unknown"
    return flags


def incomplete_chest_record():
    flags = record()
    flags["chest"] = "incomplete"
    return flags


class NavigationNeverSuppliesEvidence(unittest.TestCase):

    def assertSafeCodes(self, codes):
        self.assertEqual(codes, sorted(codes))
        for code in codes:
            self.assertIsInstance(code, str)
            self.assertTrue(code and set(code) <= SAFE_CODE_CHARS, code)
            self.assertNotIn(MARKER.lower(), code)

    def assertNotReady(self, slot, flags, expected=None):
        state, codes = verdict(slot, flags)
        self.assertIn(state, ADAPTER["states"])
        self.assertNotEqual(state, "ready_for_manager")
        if expected is not None:
            self.assertEqual(state, expected)
        self.assertSafeCodes(codes)
        return state, codes

    def test_plane_indices_hit_boundaries_without_off_by_one(self):
        for shape, spacing in zip(SHAPES, SPACINGS):
            for limit in LIMITS:
                first = nav(shape, spacing, limit)
                self.assertEqual(first, nav(shape, spacing, limit))
                for plane, axis in ADAPTER["planes"].items():
                    n, idx = shape[axis], indices_of(first, plane)
                    with self.subTest(shape=shape, limit=limit, plane=plane):
                        self.assertTrue(all(type(i) is int for i in idx))
                        self.assertEqual(len(idx), len(set(idx)))
                        self.assertTrue(all(0 <= i < n for i in idx))
                        self.assertIn(0, idx)
                        self.assertIn(n - 1, idx)
                        self.assertTrue((n - 1) // 2 in idx or n // 2 in idx)
                        self.assertLessEqual(len(idx), min(limit, n))
                        self.assertGreaterEqual(len(idx), min(3, n))

    def test_transposed_axes_follow_their_own_dimension(self):
        shape, spacing = (7, 2, 9), (0.3, 4.0, 1.25)
        flipped = nav(shape[::-1], spacing[::-1], 5)
        original = nav(shape, spacing, 5)
        self.assertEqual(indices_of(original, "axial"),
                         indices_of(flipped, "sagittal"))
        self.assertEqual(indices_of(original, "sagittal"),
                         indices_of(flipped, "axial"))
        self.assertEqual(indices_of(original, "coronal"), [0, 1])

    def test_invalid_navigation_inputs_are_refused(self):
        good_shape, good_spacing = (4, 4, 4), (1.0, 1.0, 1.0)
        bad_calls = [
            (good_shape, good_spacing, 2), (good_shape, good_spacing, 65),
            (good_shape, good_spacing, True), (good_shape, good_spacing, 3.0),
            ((1, 4, 4), good_spacing, 3), ((8193, 4, 4), good_spacing, 3),
            ((True, 4, 4), good_spacing, 3), ((4, 4), good_spacing, 3),
            (good_shape, (0.0, 1.0, 1.0), 3), (good_shape, (-1.0, 1.0, 1.0), 3),
            (good_shape, (math.nan, 1.0, 1.0), 3),
            (good_shape, (math.inf, 1.0, 1.0), 3),
            (good_shape, (True, 1.0, 1.0), 3),
        ]
        for args in bad_calls:
            with self.subTest(args=args):
                with self.assertRaises((ValueError, TypeError)):
                    nav(*args)

    def test_extents_are_finite_and_density_invariant(self):
        for shape, spacing in zip(SHAPES, SPACINGS):
            sparse = nav(shape, spacing, 3).get(ADAPTER["extents_key"])
            self.assertIsNotNone(sparse, "adapter extents_key assumption")
            for limit in LIMITS:
                dense = nav(shape, spacing, limit)[ADAPTER["extents_key"]]
                self.assertEqual(dense, sparse)
            for plane in ADAPTER["planes"]:
                values = sparse[plane]
                values = values if isinstance(values, (list, tuple)) else [values]
                self.assertTrue(all(math.isfinite(v) and v > 0 for v in values))

    def test_complete_human_record_alone_reaches_manager(self):
        for limit in LIMITS:
            nav((64, 65, 10), (0.5, 0.5, 3.0), limit)
            flags = record()
            state, codes = verdict(ADAPTER["slot_c"], flags)
            self.assertEqual(state, "ready_for_manager")
            self.assertSafeCodes(codes)
            self.assertEqual(flags, record())

    def test_density_never_converts_unknown_partial_or_incomplete(self):
        cases = ((unknown_organ_record, "pending"),
                 (incomplete_chest_record, "reject"),
                 (partial_record, None))
        for factory, expected in cases:
            for limit in LIMITS:
                samples = nav((64, 65, 10), (0.5, 0.5, 3.0), limit)
                with self.subTest(case=factory.__name__, limit=limit):
                    self.assertNotReady(ADAPTER["slot_c"], factory(), expected)
                    smuggled = factory()
                    smuggled["navigation"] = copy.deepcopy(samples)
                    self.assertNotReady(ADAPTER["slot_c"], smuggled)
        self.assertNotReady(ADAPTER["slot_other"], unknown_organ_record())

    def test_automatic_signoff_and_free_text_are_not_evidence(self):
        samples = nav((7, 2, 9), (0.3, 4.0, 1.25), 64)
        attempts = []
        for chest in ("true", 1, "yes", None, MARKER):
            attempts.append(record(chest=chest))
        missing_flag = record()
        del missing_flag[ADAPTER["chest_flag"]]
        attempts.append(missing_flag)
        for key, value in (("auto_signoff", True), ("navigation", samples),
                           ("note", MARKER)):
            extra = record()
            extra[key] = copy.deepcopy(value)
            attempts.append(extra)
        bad_view = record()
        bad_view["spleen"]["axial"] = MARKER
        attempts.extend([bad_view, {}, record(view_value="")])
        for flags in attempts:
            with self.subTest(flags=repr(flags)[:80]):
                self.assertNotReady(ADAPTER["slot_c"], flags)

    def test_direct_density_to_coverage_link_is_not_expressible(self):
        self.skipTest("Contract gap: coverage(slot, flags) takes no samples, "
                      "so density can only be checked by smuggling extra "
                      "fields; a native link remains unproved.")