"""AS-085 rehearsal: subject17.verify_identity gates before subject18.pixel_budget.
Handoff assumptions: PM injects subject17/subject18 globals; an ok identity result
has empty reasons; memory ok means required_bytes fits the budget; extra header keys
are tolerated; 9 bytes/voxel is a strict lower bound. Unproved: exact
required_bytes and scratch size, budget-equality semantics, specific reason codes,
absence of dimension-proportional allocation, real-file or decoded-pixel behaviour.
_gate is test orchestration, not production code. All data synthetic; no clinical meaning."""
import copy
import hashlib
import json
import unittest

STUDY = "9.8.7.1"
SERIES = "9.8.7.1.2"
FRAME = "9.8.7.1.3"
SYNTAX = "9.8.7.9.1"
SLICES = 3
UIDS = (STUDY, SERIES, FRAME, SYNTAX)


def _header(i, **over):
    h = {
        "StudyInstanceUID": STUDY, "SeriesInstanceUID": SERIES,
        "SOPInstanceUID": f"{SERIES}.{i + 1}", "FrameOfReferenceUID": FRAME,
        "Modality": "CT", "ImageType": ["ORIGINAL", "PRIMARY", "AXIAL"],
        "NumberOfFrames": 1, "Rows": 64, "Columns": 64, "BitsAllocated": 16,
        "BitsStored": 12, "HighBit": 11, "SamplesPerPixel": 1,
        "PixelRepresentation": 0, "PhotometricInterpretation": "MONOCHROME2",
        "RescaleSlope": 1.0, "RescaleIntercept": -1024.0, "TransferSyntaxUID": SYNTAX,
    }
    h.update(over)
    return h


def _fixture(n=SLICES, **over):
    plan = {"SeriesInstanceUID": SERIES, "StudyInstanceUID": STUDY, "count": n}
    return plan, [_header(i, **over) for i in range(n)]


def _floor(headers):
    return 9 * headers[0]["Rows"] * headers[0]["Columns"] * len(headers)


def _ample(headers):
    return 16 * headers[0]["Rows"] * headers[0]["Columns"] * (len(headers) + 1)


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _gate(identity, budget_fn, plan, headers, allowed, budget):
    idr = identity(plan, headers)
    if not (isinstance(idr, dict) and idr.get("ok") is True):
        return "identity", idr
    mem = budget_fn(headers, allowed, budget)
    if not (isinstance(mem, dict) and mem.get("ok") is True):
        return "memory", mem
    return "pass", mem


class _Spy:
    def __init__(self, name, fn, log):
        self.name, self.fn, self.log, self.args = name, fn, log, []

    def __call__(self, *args):
        self.log.append(self.name)
        self.args.append(args)
        return self.fn(*args)


class _PixelTrap:
    """Stands in for a pixel payload; any decode-like access is counted."""

    def __init__(self):
        self.touches = 0

    def _hit(self, *a, **k):
        self.touches += 1
        raise AssertionError("pixel payload touched")

    __len__ = __iter__ = __bytes__ = __getitem__ = __index__ = __buffer__ = _hit


class HeaderIdentityMemoryIntegration(unittest.TestCase):
    def setUp(self):
        g = globals()
        for name in ("subject17", "subject18"):
            if name not in g:
                self.fail(f"{name} was not supplied by the PM harness")
        self.identity = g["subject17"].verify_identity
        self.budget_fn = g["subject18"].pixel_budget
        self.plan, self.headers = _fixture()
        self.allowed = [SYNTAX]

    def _check_identity_shape(self, r):
        self.assertIsInstance(r, dict)
        self.assertEqual(set(r), {"ok", "reasons", "count"})
        self.assertIsInstance(r["ok"], bool)
        self.assertIsInstance(r["reasons"], list)
        self.assertTrue(all(isinstance(c, str) for c in r["reasons"]))
        self.assertEqual(r["reasons"], sorted(set(r["reasons"])))
        self.assertIs(type(r["count"]), int)

    def _check_memory_shape(self, r):
        self.assertIsInstance(r, dict)
        self.assertIsInstance(r.get("ok"), bool)
        self.assertIsInstance(r.get("reason"), str)
        self.assertIs(type(r.get("required_bytes")), int)

    def _assert_no_echo(self, result, *extra):
        text = json.dumps(result, sort_keys=True, default=repr)
        for uid in UIDS + extra:
            self.assertNotIn(uid, text)

    def test_complete_fixture_passes_combined_gate(self):
        idr = self.identity(self.plan, self.headers)
        self._check_identity_shape(idr)
        self.assertTrue(idr["ok"])
        self.assertEqual(idr["reasons"], [])
        self.assertEqual(idr["count"], SLICES)
        mem = self.budget_fn(self.headers, self.allowed, _ample(self.headers))
        self._check_memory_shape(mem)
        self.assertTrue(mem["ok"])
        self.assertGreaterEqual(mem["required_bytes"], _floor(self.headers))
        self._assert_no_echo(idr)
        self._assert_no_echo(mem)
        stage, _ = _gate(self.identity, self.budget_fn, self.plan,
                         self.headers, self.allowed, _ample(self.headers))
        self.assertEqual(stage, "pass")

    def test_identity_alone_cannot_catch_excessive_allocation(self):
        cases = {
            "tiny_budget": ({}, 1, False),
            "huge_dimensions": ({"Rows": 8192, "Columns": 8192}, 64 * 2 ** 20, False),
            "invalid_bits": ({"BitsAllocated": 8}, None, True),
        }
        for label, (over, budget, invalid) in cases.items():
            with self.subTest(label):
                plan, headers = _fixture(**over)
                budget = budget or _ample(headers)
                idr = self.identity(plan, headers)
                self._check_identity_shape(idr)
                self.assertTrue(idr["ok"], "identity contract ignores pixel geometry")
                mem = self.budget_fn(headers, self.allowed, budget)
                self._check_memory_shape(mem)
                self.assertFalse(mem["ok"])
                if invalid:
                    self.assertEqual(mem["required_bytes"], 0)
                else:
                    self.assertGreaterEqual(mem["required_bytes"], _floor(headers))
                    self.assertGreater(mem["required_bytes"], budget)
                stage, _ = _gate(self.identity, self.budget_fn, plan, headers,
                                 self.allowed, budget)
                self.assertEqual(stage, "memory")

    def test_memory_alone_cannot_catch_foreign_series(self):
        foreign = "9.8.7.5.2"

        def series(p, h): h[1]["SeriesInstanceUID"] = foreign
        def study(p, h): h[0]["StudyInstanceUID"] = foreign
        def frame(p, h): h[2]["FrameOfReferenceUID"] = foreign
        def scout(p, h): h[1]["ImageType"] = ["DERIVED", "SECONDARY", "LOCALIZER"]
        def dup_sop(p, h): h[1]["SOPInstanceUID"] = h[0]["SOPInstanceUID"]
        def plan_series(p, h): p["SeriesInstanceUID"] = foreign
        def plan_count(p, h): p["count"] = SLICES + 1

        for mutate in (series, study, frame, scout, dup_sop, plan_series, plan_count):
            with self.subTest(mutate.__name__):
                plan, headers = _fixture()
                mutate(plan, headers)
                mem = self.budget_fn(headers, self.allowed, _ample(headers))
                self._check_memory_shape(mem)
                self.assertTrue(mem["ok"], "memory contract ignores series identity")
                idr = self.identity(plan, headers)
                self._check_identity_shape(idr)
                self.assertFalse(idr["ok"])
                self.assertTrue(idr["reasons"])
                self._assert_no_echo(idr, foreign)
                stage, _ = _gate(self.identity, self.budget_fn, plan, headers,
                                 self.allowed, _ample(headers))
                self.assertEqual(stage, "identity")

    def test_gate_order_and_early_exit(self):
        log = []
        ident = _Spy("identity", self.identity, log)
        mem = _Spy("memory", self.budget_fn, log)
        self.headers[1]["SeriesInstanceUID"] = "9.8.7.5.2"
        stage, _ = _gate(ident, mem, self.plan, self.headers, self.allowed, 1)
        self.assertEqual(stage, "identity")
        self.assertEqual(log, ["identity"], "memory stage must not run after identity failure")
        log.clear()
        plan, headers = _fixture()
        stage, result = _gate(ident, mem, plan, headers, self.allowed, 1)
        self.assertEqual(stage, "memory")
        self.assertEqual(log, ["identity", "memory"])
        self.assertFalse(result["ok"])

    def test_sources_preserved_and_shared_across_stages(self):
        log = []
        ident = _Spy("identity", self.identity, log)
        mem = _Spy("memory", self.budget_fn, log)
        snapshot = copy.deepcopy((self.plan, self.headers, self.allowed))
        before = _digest(snapshot)
        budget = _ample(self.headers)
        stage, _ = _gate(ident, mem, self.plan, self.headers, self.allowed, budget)
        self.assertEqual(stage, "pass")
        self.assertEqual((self.plan, self.headers, self.allowed), snapshot)
        self.assertEqual(_digest((self.plan, self.headers, self.allowed)), before)
        self.assertIs(ident.args[0][1], self.headers)
        self.assertIs(mem.args[0][0], self.headers)
        again = _gate(self.identity, self.budget_fn, self.plan, self.headers,
                      self.allowed, budget)
        self.assertEqual(again[0], "pass", "a repeat run on preserved inputs must agree")

    def test_no_pixel_payload_touched(self):
        traps = [_PixelTrap() for _ in self.headers]
        for h, trap in zip(self.headers, traps):
            h["PixelData"] = trap
        idr = self.identity(self.plan, self.headers)
        self._check_identity_shape(idr)
        mem = self.budget_fn(self.headers, self.allowed, _ample(self.headers))
        self._check_memory_shape(mem)
        self.assertEqual([t.touches for t in traps], [0] * len(traps))
        # Limitation: the contracts do not say whether an extra PixelData key is
        # tolerated, so only the absence of payload access is asserted here.