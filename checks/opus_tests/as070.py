"""Deterministic generative regression suite for AS-020 decide(expected, receipts, accepted).

Fixtures are pinned to synthetic task AS-001 with fake SHA-derived hashes only.
Ambiguities: the reason text is unspecified, so only its type, stability and the
absence of raw input values are checked. The contract does not say whether a
returned attempt with tests_passed False is review or hold, so that case accepts
both. A failed attempt beside a later verified one is treated as non-contradictory.
"""
import copy
import hashlib
import json
import random
import unittest

ACTIONS = {"hold", "review", "ready", "done"}
PROV = ("task", "packet_sha256", "base_sha", "model")


def h64(tag):
    return hashlib.sha256(("syn-" + tag).encode()).hexdigest()


def h40(tag):
    return hashlib.sha1(("syn-" + tag).encode()).hexdigest()


def exp_(tag="x"):
    return {"task": "AS-001", "packet_sha256": h64("pkt-" + tag),
            "base_sha": h40("base-" + tag), "model": "synthetic-model"}


def rec(e, attempt, status, alive=False, tag="x", tests=True, ok=True):
    r = {k: e[k] for k in PROV}
    r.update(attempt=attempt, status=status, alive=alive)
    if status == "returned":
        r.update(response_sha256=h64("resp-" + tag), file_sha256=h64("resp-" + tag),
                 tests_passed=tests, manager_approved=ok)
    return r


def ready_case(tag="x"):
    e = exp_(tag)
    return e, [rec(e, 1, "returned", tag=tag)], None


def call(e, rs, acc):
    return subject.decide(e, rs, acc)  # noqa: F821 - injected by the manager


def _put(k, v):
    return lambda e, rs, a: (e, [dict(rs[0], **{k: v})] + rs[1:], a)


def _drop(k):
    return lambda e, rs, a: (e, [{x: y for x, y in rs[0].items() if x != k}], a)


def _both(k, f):  # corrupt expected and receipts consistently: isolates format checks
    return lambda e, rs, a: (dict(e, **{k: f(e[k])}),
                             [dict(r, **{k: f(r[k])}) for r in rs], a)


NEG = [  # one-change negatives applied to the ready control; each must hold
    ("N01", lambda e, rs, a: (e, [], a)),
    ("N02", _put("task", "AS-002")),
    ("N03", lambda e, rs, a: _put("packet_sha256", h64("pkt-other"))(e, rs, a)),
    ("N04", lambda e, rs, a: _put("base_sha", h40("base-other"))(e, rs, a)),
    ("N05", _put("model", "other-model")),
    ("N06", lambda e, rs, a: _put("response_sha256", rs[0]["response_sha256"].upper())(e, rs, a)),
    ("N07", lambda e, rs, a: _put("response_sha256", rs[0]["response_sha256"][:63])(e, rs, a)),
    ("N08", _put("file_sha256", "g" * 64)),
    ("N09", _drop("response_sha256")),
    ("N10", _drop("file_sha256")),
    ("N11", _put("tests_passed", 1)),
    ("N12", _put("manager_approved", "true")),
    ("N13", _put("tests_passed", None)),
    ("N14", _put("attempt", 0)),
    ("N15", _put("attempt", "1")),
    ("N16", _put("status", "succeeded")),
    ("N17", lambda e, rs, a: (e, rs, h64("resp-other"))),
    ("N18", lambda e, rs, a: (e, rs, "zz")),
    ("N19", lambda e, rs, a: (e, rs + [rec(e, 1, "failed")], a)),
    ("N20", lambda e, rs, a: (e, rs + [rec(e, 2, "returned", tag="y")], a)),
    ("N21", lambda e, rs, a: (e, rs + [rec(e, 2, "failed"), rec(e, 3, "failed")], a)),
    ("N22", lambda e, rs, a: (e, rs + [rec(e, 2, "running", alive=True)], a)),
    ("N23", _both("task", lambda v: "AS-01")),
    ("N24", _both("packet_sha256", str.upper)),
    ("N25", _both("base_sha", lambda v: v[:39])),
]


def prefixes(e, tag="x"):
    f1 = rec(e, 1, "failed")
    return [("P0", []), ("P1", [rec(e, 1, "running", alive=True)]),
            ("P2", [rec(e, 1, "running", alive=False)]),  # interrupted attempt
            ("P3", [f1]), ("P4", [f1, rec(e, 2, "running", alive=True)]),
            ("P5", [f1, rec(e, 2, "returned", tag=tag, tests=False, ok=False)]),
            ("P6", [f1, rec(e, 2, "returned", tag=tag, ok=False)]),
            ("P7", [f1, rec(e, 2, "returned", tag=tag)])]


def pool():
    e, rs, a = ready_case()
    out = [("C1", e, rs, a), ("C2", e, rs, h64("resp-x"))]
    for lab, f in NEG:
        out.append((lab,) + f(*copy.deepcopy((e, rs, a))))
    for lab, prs in prefixes(e):
        out += [(lab, e, prs, None), (lab + "a", e, prs, h64("resp-x"))]
    return out


class TestControls(unittest.TestCase):
    def test_ready_done_review_controls(self):
        e, rs, a = ready_case()
        self.assertEqual(call(e, rs, a)["action"], "ready", "C1")
        self.assertEqual(call(e, rs, h64("resp-x"))["action"], "done", "C2")
        self.assertEqual(call(e, [rec(e, 1, "returned", ok=False)], None)["action"], "review", "C3")

    def test_shape_and_no_raw_fields(self):
        for lab, e, rs, a in pool():
            with self.subTest(idx=lab):
                raw = {v for d in [e] + rs for v in d.values() if isinstance(v, str) and len(v) >= 39}
                raw |= {a} if a else set()
                res = call(copy.deepcopy(e), copy.deepcopy(rs), a)
                self.assertIsInstance(res, dict, lab)
                self.assertIn(res.get("action"), ACTIONS, lab)  # never "retry"
                self.assertIsInstance(res.get("reason"), str, lab)
                dumped = json.dumps(res, default=str)
                self.assertFalse(any(v in dumped for v in raw), lab)


class TestNegatives(unittest.TestCase):
    def test_one_change_negatives_hold_across_hash_families(self):
        rng = random.Random(20020)
        tags = ["x"] + ["t%d" % rng.randrange(10**6) for _ in range(4)]
        for t_i, tag in enumerate(tags):
            base = ready_case(tag)
            for lab, f in NEG:
                with self.subTest(idx="%s/%d" % (lab, t_i)):
                    e, rs, a = f(*copy.deepcopy(base))
                    self.assertEqual(call(e, rs, a)["action"], "hold", "%s/%d" % (lab, t_i))


class TestTraces(unittest.TestCase):
    def test_prefixes_of_job_trace(self):
        e = exp_()
        want = {"P0": "hold", "P1": "hold", "P2": "hold", "P3": "hold",
                "P4": "hold", "P6": "review", "P7": "ready"}
        for lab, rs in prefixes(e):
            with self.subTest(idx=lab):
                got = call(e, copy.deepcopy(rs), None)["action"]
                if lab == "P5":  # tests False: review vs hold unspecified
                    self.assertIn(got, {"review", "hold"}, lab)
                else:
                    self.assertEqual(got, want[lab], lab)
                acc = call(e, copy.deepcopy(rs), h64("resp-x"))["action"]
                if lab == "P7":
                    self.assertEqual(acc, "done", lab + "a")
                else:
                    self.assertNotIn(acc, {"ready", "done"}, lab + "a")
                bad = call(e, copy.deepcopy(rs), h64("resp-other"))["action"]
                self.assertNotIn(bad, {"ready", "done"}, lab + "c")

    def test_idempotent_and_non_mutating(self):
        for lab, e, rs, a in pool():
            with self.subTest(idx=lab):
                snap = copy.deepcopy((e, rs, a))
                first, second = call(e, rs, a), call(e, rs, a)
                self.assertEqual(first, second, lab)
                self.assertEqual((e, rs, a), snap, lab)

    def test_acceptance_at_most_once(self):
        rng = random.Random(70)
        for lab, e, rs, _ in pool():
            for k, acc in enumerate((h64("resp-x"), h64("acc-%d" % rng.randrange(999)))):
                with self.subTest(idx="%s/%d" % (lab, k)):
                    self.assertNotEqual(call(e, copy.deepcopy(rs), acc)["action"], "ready", lab)
        e, rs, _ = ready_case("m")
        self.assertEqual(call(e, rs, None)["action"], "ready", "A1")
        for k in range(2):  # repeated after acceptance stays done
            self.assertEqual(call(e, rs, rs[0]["response_sha256"])["action"], "done", "A2/%d" % k)

    def test_receipt_order_invariance(self):
        # Attempts are identified by attempt ID, so list order should not matter.
        rng = random.Random(7020)
        e = exp_()
        cases = [(lab, rs) for lab, rs in prefixes(e) if len(rs) == 2]
        for i in range(24):
            tests, ok = rng.choice([True, False]), rng.choice([True, False])
            cases.append(("R%02d" % i, [rec(e, 1, "failed"),
                                        rec(e, 2, "returned", tag="g%d" % i, tests=tests, ok=ok)]))
        base = ready_case()
        for lab, f in NEG[18:22]:
            cases.append((lab, f(*copy.deepcopy(base))[1]))
        for lab, rs in cases:
            for acc in (None, h64("resp-x")):
                with self.subTest(idx=lab, acc=acc is not None):
                    self.assertEqual(call(e, copy.deepcopy(rs), acc),
                                     call(e, copy.deepcopy(rs[::-1]), acc), lab)

    def test_hash_renaming_invariance(self):
        rng = random.Random(1)
        ref_ready = call(*ready_case())
        e0 = exp_()
        ref_review = call(e0, [rec(e0, 1, "returned", ok=False)], None)
        for i in range(20):
            tag = "h%d" % rng.randrange(10**9)
            with self.subTest(idx="H%02d" % i):
                self.assertEqual(call(*ready_case(tag)), ref_ready, "H%02d" % i)
                e = exp_(tag)
                got = call(e, [rec(e, 1, "returned", tag=tag, ok=False)], None)
                self.assertEqual(got, ref_review, "H%02d" % i)
