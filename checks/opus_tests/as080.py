import copy
import hashlib
import json
import random
import unittest

# Synthetic digests only; derived deterministically, never real data.
def _h(tag):
    return hashlib.sha256(("as080-synthetic-" + tag).encode()).hexdigest()

SRC = {c: _h("src-" + c) for c in "ABC"}
SRC_X = _h("src-X")
VER = {n: _h("ver-" + n) for n in ("v1", "v2", "v3")}
DIGESTS = list(SRC.values()) + [SRC_X] + list(VER.values())
DEL = object()

def sel(c, s=None): return {"kind": "select", "case": c, "source": s or SRC[c]}
def dev(c): return {"kind": "develop", "case": c}
def frz(v): return {"kind": "freeze", "version": VER[v]}
def sc(c, r, v, s=None):
    return {"kind": "score", "case": c, "repeat": r, "version": VER[v], "source": s or SRC[c]}
def rev(): return {"kind": "revise"}
def six(v): return [sc(c, r, v) for r in (1, 2) for c in "ABC"]

S = [sel("A"), sel("B"), sel("C")]
D = [dev("A"), dev("B")]
T0 = S + D + [frz("v1")] + six("v1")  # valid six runs, no revision
T1 = (S + D + [frz("v1")] + six("v1")[:4] + [rev()] + D  # revision after C scored
      + [frz("v2"), sc("A", 1, "v2"), sc("B", 1, "v2"), sc("A", 2, "v2"), sc("B", 2, "v2")])
T2 = S + D + [frz("v1"), sc("A", 1, "v1"), rev()] + D + [frz("v2")] + six("v2")  # revision before C
T3 = T1 + [rev()] + D + [frz("v3")]  # exposure must persist across a second revision
TRACES = [("T0", T0), ("T1", T1), ("T2", T2), ("T3", T3)]

ALPHABET = ([sel("A"), sel("A", SRC_X), sel("C"), dev("A"), dev("B"), dev("C"),
             frz("v1"), frz("v2"), frz("v3"), rev(), sc("B", 1, "v1", SRC_X), sc("A", 3, "v1")]
            + [sc(c, r, v) for v in ("v1", "v2") for c in "ABC" for r in (1, 2)])


def oracle(events):
    """Independent model. Verdict True legal, False illegal, None = contract ambiguous (skipped)."""
    picked, developed, used, scored = {}, set(), set(), set()
    ver, exposed, revised = None, False, False
    for e in events:
        k = e["kind"]
        if k == "select":
            if e["case"] in picked or developed or ver or revised:
                return False, None
            if e["source"] in picked.values():
                return None, None  # whether sources must differ across series is unspecified
            picked[e["case"]] = e["source"]
        elif k == "develop":
            if len(picked) < 3 or e["case"] not in ("A", "B"):
                return False, None
            if e["case"] in developed or ver:
                return None, None  # repeated or post-freeze development is unspecified
            developed.add(e["case"])
        elif k == "freeze":
            if developed != {"A", "B"} or e["version"] in used:
                return False, None
            if ver:
                return None, None  # second freeze without revision is unspecified
            ver = e["version"]
            used.add(ver)
        elif k == "score":
            key = (e["case"], e["repeat"])
            if (ver is None or e["version"] != ver or e["source"] != picked.get(e["case"])
                    or e["repeat"] not in (1, 2) or key in scored or (e["case"] == "C" and exposed)):
                return False, None
            scored.add(key)
        else:
            if ver is None:
                return None, None  # revision before any (new) freeze is unspecified
            exposed = exposed or any(c == "C" for c, _ in scored)
            scored, developed, ver, revised = set(), set(), None, True
    return True, {"scored": len(scored), "exposed": exposed, "revised": revised}


class AssessFreezeLifecycleRegression(unittest.TestCase):
    def call(self, events, tag):
        snap = copy.deepcopy(events)
        res = subject.assess_freeze(events)
        self.assertEqual(events, snap, f"{tag}: input mutated")
        self.assertIsInstance(res, dict, f"{tag}: result not dict")
        try:
            dump = json.dumps(res, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError):
            self.fail(f"{tag}: result not JSON-safe")
        self.assertEqual(json.loads(dump), res, f"{tag}: JSON round trip differs")
        for d in DIGESTS:
            self.assertNotIn(d, dump, f"{tag}: digest leaked")
        self.assertIs(type(res.get("ok")), bool, f"{tag}: ok not bool")
        # Exact reason key name is unspecified ("reason code"); accept either spelling.
        self.assertTrue(any(isinstance(res.get(k), str) for k in ("reason", "reason_code")),
                        f"{tag}: no reason code")
        self.assertIn("completed_runs", res, tag)
        self.assertIn("reserved_exposed", res, tag)
        return res

    def check(self, events, tag):
        verdict, info = oracle(events)
        if verdict is None:
            return 0
        res = self.call(events, tag)
        self.assertIs(res["ok"], verdict, f"{tag}: expected ok={verdict}")
        if verdict:
            self.assertIs(res["reserved_exposed"], info["exposed"], f"{tag}: exposure flag")
            if not info["revised"]:  # run counting after a revision is not pinned by the contract
                self.assertEqual(res["completed_runs"], info["scored"], f"{tag}: completed_runs")
        return 1

    def test_control_six_runs_passes(self):
        res = self.call(T0, "ctl")
        self.assertIs(res["ok"], True, "ctl: ok")
        self.assertEqual(res["completed_runs"], 6, "ctl: runs")
        self.assertIs(res["reserved_exposed"], False, "ctl: exposed")
        self.assertEqual(self.call(copy.deepcopy(T0), "ctl2"), res, "ctl: nondeterministic")

    def test_legal_trace_prefixes(self):
        for name, trace in TRACES:
            for i in range(len(trace) + 1):
                self.assertIs(oracle(trace[:i])[0], True, f"oracle {name}[:{i}]")
                self.check(trace[:i], f"{name}[:{i}]")

    def test_one_step_extensions_of_every_prefix(self):
        seen, n = set(), 0
        for name, trace in TRACES:
            for i in range(len(trace) + 1):
                key = json.dumps(trace[:i], sort_keys=True)
                if key in seen:
                    continue
                seen.add(key)
                for j, e in enumerate(ALPHABET):
                    n += self.check(trace[:i] + [e], f"{name}[:{i}]+x{j}")
        self.assertGreater(n, 400, "too many extensions skipped as ambiguous")

    def test_single_deletions_and_adjacent_swaps(self):
        for name, trace in TRACES:
            for i in range(len(trace)):
                self.check(trace[:i] + trace[i + 1:], f"{name}-del{i}")
                if i + 1 < len(trace) and trace[i] != trace[i + 1]:
                    sw = list(trace)
                    sw[i], sw[i + 1] = sw[i + 1], sw[i]
                    self.check(sw, f"{name}-swap{i}")

    def test_seeded_random_walks(self):
        rng, n = random.Random(80), 0
        for w in range(80):
            seq = []
            for _ in range(rng.randrange(4, 24)):
                legal = [e for e in ALPHABET if oracle(seq + [e])[0] is True]
                seq.append(rng.choice(legal if legal and rng.random() < 0.85 else ALPHABET))
                if oracle(seq)[0] is not True:
                    break
            n += self.check(seq, f"walk{w}")
        self.assertGreater(n, 40, "too many walks skipped")

    def test_named_lifecycle_scenarios(self):
        cases = [
            ("premature-develop", S[:2] + [dev("A")], False),
            ("premature-C-score", S + D + [sc("C", 1, "v1")], False),
            ("freeze-missing-B", S + [dev("A"), frz("v1")], False),
            ("revise-before-C", T2, True),
            ("C-after-exposure", T1 + [sc("C", 1, "v2")], False),
            ("C-after-second-revision", T3 + [sc("C", 1, "v3")], False),
            ("stale-version-replay", T1[:-4] + [sc("A", 1, "v1")], False),
            ("score-after-revise-unfrozen", T2[:9] + [sc("B", 1, "v1")], False),
            ("reused-freeze", T1[:-5] + [frz("v1")], False),
            ("duplicate-repeat", T0[:7] + [sc("A", 1, "v1")], False),
            ("reselect-source", S + [sel("A", SRC_X)], False),
            ("wrong-source-evidence", T0[:6] + [sc("A", 1, "v1", SRC_X)], False),
        ]
        for tag, events, expected in cases:
            self.assertIs(oracle(events)[0], expected, f"oracle {tag}")
            self.check(events, tag)

    def test_malformed_one_change_negatives(self):
        muts = [("extra-key", 0, {"note": "x"}), ("upper-hex", 1, {"source": SRC["B"].upper()}),
                ("short-hex", 6, {"source": SRC["A"][:63]}), ("nonhex-ver", 5, {"version": "g" * 64}),
                ("bad-kind", 3, {"kind": "Develop"}), ("bad-case", 2, {"case": "D"}),
                ("repeat-str", 7, {"repeat": "1"}), ("repeat-zero", 8, {"repeat": 0}),
                ("no-source", 9, {"source": DEL}), ("no-version", 10, {"version": DEL}),
                ("no-case", 4, {"case": DEL}), ("no-kind", 11, {"kind": DEL})]
        for tag, i, change in muts:
            events = copy.deepcopy(T0)
            for k, v in change.items():
                events[i].pop(k, None) if v is DEL else events[i].__setitem__(k, v)
            self.assertIs(self.call(events, f"mut-{tag}")["ok"], False, f"mut-{tag}: accepted")
        events = copy.deepcopy(T0)
        events[4] = ["develop", "B"]
        self.assertIs(self.call(events, "mut-nondict")["ok"], False, "mut-nondict: accepted")