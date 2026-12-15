"""Integration rehearsal: subject29.make_case feeding subject18.pixel_budget.
Assumptions: PM injects globals subject29 and subject18; allowed syntaxes are
passed as a frozenset; the raw slice scratch is Rows*Columns*2 bytes, giving
9*N*R*C + 2*R*C; make_case faults alter only what AS-029 describes.
Reason codes are unspecified, so only their type and non-leakage are checked.
Unproved: specific reason codes, the 2/4096 slice and 8192 dimension limits,
non-proportional memory use, strict-integer and boolean rejection, and any
geometric validation, which is deliberately outside this gate."""
import copy
import hashlib
import json
import random
import unittest

SYNTAX = "1.2.840.10008.1.2.1"
ALLOWED = frozenset({SYNTAX})
OTHER_SYNTAX = "1.2.840.10008.1.2"
LARGE = 10 ** 12
DECODE_KEYS = ("Rows", "Columns", "BitsAllocated", "BitsStored", "HighBit",
               "PixelRepresentation", "SamplesPerPixel",
               "PhotometricInterpretation", "RescaleSlope", "RescaleIntercept",
               "TransferSyntaxUID", "NumberOfFrames")
UID_KEYS = ("StudyInstanceUID", "SeriesInstanceUID", "SOPInstanceUID",
            "FrameOfReferenceUID")
OUTSIDE_GATE = ("missing", "duplicate", "mixed_frame", "scout", "shift",
                "inconsistent_spacing", "unknown_age")


def _case(fault=None, seed=1):
    return copy.deepcopy(subject29.make_case(fault=fault, seed=seed))


def _budget(headers, budget=LARGE, allowed=ALLOWED):
    return subject18.pixel_budget(headers, allowed, budget)


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _decode_view(header):
    return {key: header.get(key) for key in DECODE_KEYS}


def _formula(headers):
    rows, cols = headers[0]["Rows"], headers[0]["Columns"]
    return 9 * len(headers) * rows * cols + 2 * rows * cols


class DecodeGateRehearsal(unittest.TestCase):
    def setUp(self):
        self.case = _case()
        self.headers = self.case["headers"]

    def assertShape(self, result):
        self.assertTrue({"ok", "reason", "required_bytes"} <= set(result))
        self.assertIs(type(result["required_bytes"]), int)
        self.assertIsInstance(result["reason"], str)

    def assertRefused(self, result, headers):
        self.assertShape(result)
        self.assertIs(result["ok"], False)
        self.assertEqual(result["required_bytes"], 0)
        self.assertTrue(result["reason"])
        for header in headers:
            for key in UID_KEYS:
                if key in header:
                    self.assertNotIn(str(header[key]), result["reason"])

    def test_baseline_exact_budget_and_one_byte_short(self):
        self.assertIs(self.case["expected_pass"], True)
        self.assertEqual(len(self.headers), 12)
        self.assertEqual(self.case["plan"]["count"], len(self.headers))
        self.assertEqual(self.headers[0]["TransferSyntaxUID"], SYNTAX)
        first = _decode_view(self.headers[0])
        self.assertTrue(all(_decode_view(h) == first for h in self.headers))
        before = _digest(self.headers)
        probe = _budget(self.headers)
        self.assertShape(probe)
        self.assertIs(probe["ok"], True)
        need = probe["required_bytes"]
        self.assertGreater(need, 1)
        exact = _budget(self.headers, need)
        short = _budget(self.headers, need - 1)
        self.assertIs(exact["ok"], True)
        self.assertEqual(exact["required_bytes"], need)
        self.assertShape(short)
        self.assertIs(short["ok"], False)
        self.assertEqual(short["required_bytes"], need)
        self.assertEqual(_digest(self.headers), before, "headers were mutated")

    def test_required_bytes_matches_documented_estimate(self):
        # Relies on the docstring's 2-byte raw slice scratch interpretation.
        result = _budget(self.headers)
        self.assertEqual(result["required_bytes"], _formula(self.headers))

    def test_synthetic_ordering_has_no_effect(self):
        need = _budget(self.headers)["required_bytes"]
        reference = (_budget(self.headers, need), _budget(self.headers, need - 1))
        rng = random.Random(83)
        orders = [list(reversed(self.headers))]
        for _ in range(3):
            shuffled = list(self.headers)
            rng.shuffle(shuffled)
            orders.append(shuffled)
        for index, order in enumerate(orders):
            with self.subTest(order=index):
                self.assertEqual(_budget(order, need), reference[0])
                self.assertEqual(_budget(order, need - 1), reference[1])

    def test_multiframe_refused(self):
        case = _case("multiframe")
        self.assertIs(case["expected_pass"], False)
        self.assertTrue(any(h.get("NumberOfFrames", 1) != 1
                            for h in case["headers"]), "fault not injected")
        self.assertRefused(_budget(case["headers"]), case["headers"])

    def test_zero_scale_refused(self):
        case = _case("zero_scale")
        self.assertIs(case["expected_pass"], False)
        self.assertTrue(any(h.get("RescaleSlope") == 0
                            for h in case["headers"]), "fault not injected")
        self.assertRefused(_budget(case["headers"]), case["headers"])

    def test_one_inconsistent_field_refused(self):
        variants = (("Columns", self.headers[0]["Columns"] + 1),
                    ("PixelRepresentation",
                     1 - self.headers[0]["PixelRepresentation"]),
                    ("TransferSyntaxUID", OTHER_SYNTAX))
        allowed_both = frozenset({SYNTAX, OTHER_SYNTAX})
        for key, value in variants:
            with self.subTest(field=key):
                headers = copy.deepcopy(self.headers)
                headers[5][key] = value
                self.assertRefused(_budget(headers, allowed=allowed_both),
                                   headers)

    def test_syntax_must_be_explicitly_allowed(self):
        for allowed in (frozenset({OTHER_SYNTAX}), frozenset()):
            with self.subTest(allowed=sorted(allowed)):
                self.assertRefused(_budget(self.headers, allowed=allowed),
                                   self.headers)

    def test_geometric_and_metadata_faults_pass_decode_gate(self):
        base_view = _decode_view(self.headers[0])
        base_need = _budget(self.headers)["required_bytes"]
        for fault in OUTSIDE_GATE:
            with self.subTest(fault=fault):
                case = _case(fault)
                headers = case["headers"]
                self.assertIs(case["expected_pass"], False)
                self.assertNotEqual(_digest(headers), _digest(self.headers))
                if any(_decode_view(h) != base_view for h in headers):
                    self.skipTest("contract limitation: fault altered decode "
                                  "fields, so it is not outside the gate")
                result = _budget(headers)
                self.assertShape(result)
                self.assertIs(result["ok"], True)
                self.assertGreater(result["required_bytes"], 0)
                if len(headers) == len(self.headers):
                    self.assertEqual(result["required_bytes"], base_need)