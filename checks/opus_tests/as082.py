"""AS-082 integration rehearsal: subject29.make_case feeding subject17.verify_identity.

Assumptions: the PM injects subject29 and subject17 as globals. make_case returns
fresh plain dicts. Each fault alters only its stated aspect. verify_identity ignores
geometry, age and scaling.

Unproved: what 'missing' removes (a slice or a field, and whether plan count is
adjusted); whether 'scout' is encoded through ImageType, the only route identity can
reject; exact reason codes and exception types; any geometric validity, which needs a
separate geometry check.
"""
import copy
import json
import random
import unittest

IDENTITY_FAULTS = ("missing", "duplicate", "mixed_frame", "scout", "multiframe")
GEOMETRIC_FAULTS = ("shift", "inconsistent_spacing")
UID_FIELDS = ("StudyInstanceUID", "SeriesInstanceUID",
              "FrameOfReferenceUID", "SOPInstanceUID")
RESULT_KEYS = {"ok", "reasons", "count"}


def make(fault=None, seed=1):
    """Fresh, unaliased synthetic case from the generator under test."""
    return copy.deepcopy(subject29.make_case(fault=fault, seed=seed))  # noqa: F821


def uid_tokens(case):
    """Every UID string in the case, used to prove the result does not echo them."""
    found = set()
    for item in [case.get("plan")] + list(case.get("headers") or []):
        if isinstance(item, dict):
            for key in UID_FIELDS:
                if isinstance(item.get(key), str):
                    found.add(item[key])
    return found


def scout_marked(headers):
    """True if any header carries the only scout marker AS-017 can see."""
    for h in headers:
        kinds = h.get("ImageType") if isinstance(h, dict) else None
        if isinstance(kinds, (list, tuple)) and any(
                v in ("SCOUT", "LOCALIZER") for v in kinds):
            return True
    return False


class IdentityRehearsal(unittest.TestCase):
    def identity(self, case):
        """Call verify_identity. Check result shape, input immutability and no echo."""
        plan, headers = case["plan"], case["headers"]
        snapshot = copy.deepcopy((plan, headers))
        result = subject17.verify_identity(plan, headers)  # noqa: F821
        self.assertEqual((plan, headers), snapshot, "verify_identity mutated inputs")
        self.assertIsInstance(result, dict)
        self.assertEqual(set(result), RESULT_KEYS)
        self.assertIs(type(result["ok"]), bool)
        self.assertIs(type(result["count"]), int)
        reasons = result["reasons"]
        self.assertIsInstance(reasons, list)
        self.assertTrue(all(isinstance(r, str) for r in reasons))
        self.assertEqual(reasons, sorted(set(reasons)), "reasons not sorted/unique")
        if not result["ok"]:
            self.assertTrue(reasons, "rejection without any reason code")
        text = json.dumps(result)
        for token in uid_tokens(case):
            if len(token) >= 6 and "." in token:
                self.assertNotIn(token, text, "result echoes a UID")
        return result

    # Positive: clean synthetic cases pass identity regardless of seed and order.
    def test_clean_case_passes_across_seeds_and_order(self):
        for seed in (1, 2, 7, 1234):
            with self.subTest(seed=seed):
                case = make(seed=seed)
                self.assertIs(case["expected_pass"], True)
                self.assertEqual(case["plan"]["count"], 12)
                self.assertEqual(len(case["headers"]), 12)
                result = self.identity(case)
                self.assertTrue(result["ok"], result["reasons"])
                self.assertEqual(result["count"], case["plan"]["count"])
                reordered = make(seed=seed)
                random.Random(seed + 99).shuffle(reordered["headers"])
                self.assertTrue(self.identity(reordered)["ok"])

    # Negative: each identity-level generator fault is rejected.
    def test_identity_faults_rejected(self):
        for fault in IDENTITY_FAULTS:
            with self.subTest(fault=fault):
                case = make(fault)
                self.assertIs(case["expected_pass"], False)
                result = self.identity(case)
                # 'missing' is ambiguous in AS-029. If the generator drops a slice
                # and also lowers plan.count, identity cannot see it, and this
                # assertion fails, exposing the gap.
                self.assertFalse(result["ok"],
                                 f"identity accepted fault {fault!r}")

    # Contract gap: AS-029 never names ImageType, but AS-017 can only detect
    # scouts through ImageType. This fails if the encodings do not align.
    def test_scout_fault_is_visible_to_identity_contract(self):
        case = make("scout")
        self.assertTrue(
            scout_marked(case["headers"]),
            "make_case('scout') carries no ImageType SCOUT/LOCALIZER; the AS-029 "
            "and AS-017 contracts cannot guarantee scout rejection")

    # Identity's own scout route, exercised directly at its boundary.
    def test_imagetype_marker_drives_scout_rejection(self):
        for marker in ("SCOUT", "LOCALIZER"):
            with self.subTest(marker=marker):
                case = make()
                case["headers"][5]["ImageType"] = ["DERIVED", "SECONDARY", marker]
                self.assertFalse(self.identity(case)["ok"])
        case = make()
        for h in case["headers"]:
            h["ImageType"] = ["ORIGINAL", "PRIMARY", "AXIAL"]
        self.assertTrue(self.identity(case)["ok"])

    # Proof of insufficiency: generator geometric faults pass identity, yet the
    # generator itself marks them as expected to fail.
    def test_geometric_faults_not_caught_by_identity(self):
        for fault in GEOMETRIC_FAULTS:
            with self.subTest(fault=fault):
                case = make(fault)
                self.assertIs(case["expected_pass"], False)
                result = self.identity(case)
                self.assertTrue(result["ok"],
                                f"identity unexpectedly judged geometry ({fault!r})")

    # Same proof without relying on generator semantics: blatant hand-made geometric
    # corruption of a clean case still passes identity.
    def test_handmade_geometric_corruption_passes_identity(self):
        case = make()
        h = case["headers"]
        h[1]["ImagePositionPatient"] = list(h[0]["ImagePositionPatient"])
        h[2]["ImageOrientationPatient"] = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        h[3]["PixelSpacing"] = [0.0, -1.0]
        h[4]["SliceThickness"] = 25.0
        h[6]["ImagePositionPatient"] = [1e6, -1e6, 1e6]
        result = self.identity(case)
        self.assertTrue(result["ok"], result["reasons"])

    # Fixture integrity: reproducible, isolated and validated generator output.
    def test_generator_reproducible_isolated_and_validated(self):
        state = random.getstate()
        first = subject29.make_case(seed=3)  # noqa: F821
        self.assertEqual(random.getstate(), state, "make_case touched global RNG")
        dump = json.dumps(first, sort_keys=True)
        first["headers"][0]["Modality"] = "MR"
        first["plan"]["count"] = 0
        again = subject29.make_case(seed=3)  # noqa: F821
        self.assertEqual(json.dumps(again, sort_keys=True), dump,
                         "output not reproducible or state leaked between calls")
        for bad in ({"fault": "bogus"}, {"seed": "one"}, {"seed": 1.5}):
            with self.subTest(bad=bad):
                with self.assertRaises(Exception):
                    subject29.make_case(**bad)  # noqa: F821