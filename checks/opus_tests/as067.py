import unittest, itertools, copy, random

# Synthetic regression suite for AS-017 verify_identity. `subject` is injected by the manager.
# Reason code strings are unspecified by the contract, so tests compare codes only
# structurally (sorted, unique, str) and by equality across invariant transformations.

KEYS = ("st", "st2", "se", "fr", "fr2", "s0", "s1", "s2")
VARIANTS = ("frame", "study", "LOCALIZER", "SCOUT")
PERMS = list(itertools.permutations(range(3)))


def _uid(rng):
    return "2.25." + ".".join(str(rng.randint(1, 99999)) for _ in range(rng.randint(2, 5)))


def _labels(seed):
    rng = random.Random(seed)
    while True:
        vals = [_uid(rng) for _ in KEYS]
        if len(set(vals)) == len(vals):
            return dict(zip(KEYS, vals))


def _build(L, variant=None, pos=None, order=(0, 1, 2)):
    plan = {"SeriesInstanceUID": L["se"], "StudyInstanceUID": L["st"], "count": 3}
    hs = []
    for i in range(3):
        h = {"SeriesInstanceUID": L["se"], "StudyInstanceUID": L["st"],
             "SOPInstanceUID": L["s%d" % i], "FrameOfReferenceUID": L["fr"],
             "Modality": "CT", "ImageType": ["ORIGINAL", "PRIMARY", "AXIAL"]}
        if i == pos:
            if variant == "frame":
                h["FrameOfReferenceUID"] = L["fr2"]
            elif variant == "study":
                h["StudyInstanceUID"] = L["st2"]
            elif variant in ("LOCALIZER", "SCOUT"):
                h["ImageType"] = ["ORIGINAL", "PRIMARY", variant]
        hs.append(h)
    return plan, [hs[j] for j in order]


class _Base:
    def _call(self, plan, headers, tag, L):
        p0, h0 = copy.deepcopy(plan), copy.deepcopy(headers)
        try:
            out = subject.verify_identity(plan, headers)
        except Exception as e:
            self.fail("%s raised %s" % (tag, type(e).__name__))
        self.assertTrue(plan == p0 and headers == h0, "%s: input mutated" % tag)
        self.assertTrue(isinstance(out, dict) and set(out) == {"ok", "reasons", "count"},
                        "%s: bad result keys" % tag)
        self.assertIs(type(out["ok"]), bool, "%s: ok not bool" % tag)
        r = out["reasons"]
        self.assertTrue(isinstance(r, list) and all(type(x) is str for x in r),
                        "%s: reasons not list of str" % tag)
        self.assertTrue(r == sorted(set(r)), "%s: reasons not sorted unique" % tag)
        self.assertIs(type(out["count"]), int, "%s: count not int" % tag)
        rep = repr(out)
        for k, v in L.items():
            self.assertNotIn(v, rep, "%s: discloses %s" % (tag, k))
        return out

    def _reject(self, out, tag):
        # Assumes a rejection carries at least one fixed reason code.
        self.assertTrue(out["ok"] is False and len(out["reasons"]) > 0, "%s: not rejected" % tag)

    def _same(self, a, b, tag):
        self.assertTrue(a == b, "%s: result differs from reference" % tag)


class TestControls(_Base, unittest.TestCase):
    def test_valid_all_permutations(self):
        L = _labels(1)
        ref = None
        for k, order in enumerate(PERMS):
            tag = "ctrl/o%d" % k
            out = self._call(*_build(L, order=order), tag, L)
            self.assertTrue(out["ok"] is True, "%s: valid rejected" % tag)
            # count on success: plan count and len(headers) coincide (3).
            self.assertEqual(out["count"], 3, "%s: count" % tag)
            ref = out if ref is None else ref
            self._same(out, ref, tag)

    def test_valid_optional_fields(self):
        L = _labels(2)
        L["fr"] = "2.25.0.7"  # lone zero component is permitted
        plan, hs = _build(L)
        for h in hs:
            h["NumberOfFrames"] = 1
        out = self._call(plan, hs, "ctrl/opt", L)
        self.assertTrue(out["ok"] is True, "ctrl/opt: valid rejected")


class TestForeignPosition(_Base, unittest.TestCase):
    def test_foreign_member_every_position_and_order(self):
        L = _labels(3)
        for v in VARIANTS:
            ref = None
            for pos in range(3):
                for k, order in enumerate(PERMS):
                    tag = "%s/p%d/o%d" % (v, pos, k)
                    out = self._call(*_build(L, v, pos, order), tag, L)
                    self._reject(out, tag)
                    # Membership order and which slice is foreign must not change codes.
                    ref = out if ref is None else ref
                    self._same(out, ref, tag)

    def test_plan_study_foreign_to_all(self):
        L = _labels(4)
        for k, order in enumerate(PERMS):
            plan, hs = _build(L, order=order)
            plan["StudyInstanceUID"] = L["st2"]
            self._reject(self._call(plan, hs, "planstudy/o%d" % k, L), "planstudy/o%d" % k)


class TestRelabeling(_Base, unittest.TestCase):
    def test_consistent_relabel_invariance(self):
        L1 = _labels(5)
        for r in range(5):
            L2 = _labels(100 + r)
            for v in (None,) + VARIANTS:
                for pos in (0, 1, 2):
                    tag = "relabel%d/%s/p%d" % (r, v, pos)
                    a = self._call(*_build(L1, v, pos), tag + "/a", L1)
                    b = self._call(*_build(L2, v, pos, PERMS[(r + pos) % 6]), tag + "/b", L2)
                    self._same(b, a, tag)


def _set(i, k, val):
    return lambda p, h: h[i].__setitem__(k, val)


NEGATIVES = [
    ("missing_sop", lambda p, h: h[1].pop("SOPInstanceUID")),
    ("missing_frame", lambda p, h: h[2].pop("FrameOfReferenceUID")),
    ("missing_plan_series", lambda p, h: p.pop("SeriesInstanceUID")),
    ("dup_sop", lambda p, h: h[1].__setitem__("SOPInstanceUID", h[0]["SOPInstanceUID"])),
    ("modality_mr", _set(1, "Modality", "MR")),
    ("frames_2", _set(0, "NumberOfFrames", 2)),
    ("frames_str", _set(0, "NumberOfFrames", "1")),
    ("count_mismatch", lambda p, h: p.__setitem__("count", 4)),
    ("count_float", lambda p, h: p.__setitem__("count", 3.0)),
    ("series_mismatch", _set(2, "SeriesInstanceUID", "2.25.42")),
    ("leading_zero", _set(1, "SOPInstanceUID", "2.25.042")),
    ("empty_component", _set(1, "SOPInstanceUID", "2.25..7")),
    ("trailing_dot", _set(1, "FrameOfReferenceUID", "2.25.7.")),
    ("too_long", _set(1, "SOPInstanceUID", "2." + "1" * 63)),
    ("non_ascii_digit", _set(1, "SOPInstanceUID", "2.25.\u0663")),
    ("uid_int", _set(0, "SOPInstanceUID", 2257)),
    ("nested_uid", _set(0, "SOPInstanceUID", {"x": [1, {"y": ()}]})),
    ("header_list", lambda p, h: h.__setitem__(2, [1, [2]])),
    ("single_header", lambda p, h: (p.__setitem__("count", 1), h.__delitem__(slice(1, 3)))),
]


class TestOneChangeNegatives(_Base, unittest.TestCase):
    def test_each_single_mutation_rejects(self):
        L = _labels(6)
        for name, mut in NEGATIVES:
            plan, hs = _build(L)
            mut(plan, hs)
            self._reject(self._call(plan, hs, "neg/" + name, L), "neg/" + name)

    def test_malformed_top_level(self):
        L = _labels(7)
        plan, hs = _build(L)
        for k, (p, h) in enumerate([(None, hs), (plan, None), ([], hs), (plan, {"a": 1}),
                                    (plan, tuple(hs[:1]))]):
            self._reject(self._call(p, h, "top/%d" % k, L), "top/%d" % k)