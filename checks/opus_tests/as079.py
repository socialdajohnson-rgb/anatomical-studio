import copy
import hashlib
import json
import random
import unittest

KEYS = {"fits", "needed_bytes", "remaining_bytes", "count", "reason"}
# (present, verified): missing, verified local reuse, old failed attempt (present, unverified).
STATES = ((False, False), (True, True), (True, False))


def _digest(tag):
    return hashlib.sha256(("syn-" + tag).encode()).hexdigest()


def _row(slug, kind, dig, size, present, verified):
    return {"artifact": slug, "kind": kind, "sha256": dig, "size": size,
            "present": present, "verified": verified}


def _plan(seed, states=STATES):
    """Synthetic plan: unique contents, some aliased under distinct slugs.
    Aliases of one content share kind/size/state; mixed alias states are not
    specified by the contract, so they are never generated."""
    rng = random.Random(seed)
    rows, needed, n = [], 0, 0
    for c in range(rng.randint(1, 5)):
        dig, size = _digest(f"{seed}-{c}"), rng.randint(1, 4096)
        kind = rng.choice(("wheel", "archive", "weight"))
        present, verified = rng.choice(states)
        if not (present and verified):
            needed += size
        for _ in range(rng.randint(1, 3)):
            rows.append(_row(f"zqx{seed}n{n}", kind, dig, size, present, verified))
            n += 1
    rng.shuffle(rows)
    return rows, needed


def _call(items, budget, prior):
    return subject.check_install_plan(copy.deepcopy(items), budget, prior)  # noqa: F821


def _set(key, value):
    def f(rows):
        rows[0][key] = value
    return f


def _append(**changes):
    def f(rows):
        extra = dict(rows[0])
        extra.update(changes)
        rows.append(extra)
    return f


# One-change negatives applied to an otherwise valid plan; each must give fits=False.
NEGATIVES = {
    "alias_size": lambda r: _append(artifact="zqxalias", size=r[0]["size"] + 1)(r),
    "dup_row": _append(),
    "slug_digest_conflict": _append(sha256=_digest("other")),
    "size_bool": _set("size", True),
    "size_zero": _set("size", 0),
    "size_neg": _set("size", -5),
    "size_float": lambda r: _set("size", float(r[0]["size"]))(r),
    "size_none": _set("size", None),
    "size_missing": lambda r: r[0].pop("size"),
    "sha_upper": lambda r: _set("sha256", r[0]["sha256"].upper())(r),
    "sha_short": lambda r: _set("sha256", r[0]["sha256"][:-1])(r),
    "sha_nonhex": lambda r: _set("sha256", "g" + r[0]["sha256"][1:])(r),
    "kind_bad": _set("kind", "tarball"),
    "slug_unsafe": _set("artifact", "../zqx"),
    "present_missing": lambda r: r[0].pop("present"),
}


class InstallPlanInvariants(unittest.TestCase):

    def _shape(self, res, rows, tag):
        self.assertIsInstance(res, dict, tag)
        self.assertTrue(KEYS <= set(res), tag)
        self.assertIs(type(res["fits"]), bool, tag)
        self.assertIsInstance(res["reason"], str, tag)
        self.assertTrue(type(res["count"]) is int and res["count"] >= 0, tag)
        blob = json.dumps(res, default=str)
        for r in rows:  # no raw slugs or digests leak into the summary
            self.assertNotIn(r["artifact"], blob, tag)
            self.assertNotIn(r["sha256"][:16], blob, tag)

    def test_control_exact_cap_and_over_cap(self):
        for seed in range(30):
            rows, need = _plan(seed)
            prior, tag = seed * 7, f"ctl={seed}"
            res = _call(rows, prior + need, prior)
            self._shape(res, rows, tag)
            self.assertIs(res["fits"], True, tag)
            self.assertEqual(res["needed_bytes"], need, tag)
            # Read "remaining_bytes prior to new work" as budget - prior.
            self.assertEqual(res["remaining_bytes"], need, tag)
            over = _call(rows, prior + need - 1, prior)
            self.assertIs(over["fits"], False, tag + "/over")
            self.assertEqual(over["needed_bytes"], need, tag + "/over")

    def test_budget_monotonic(self):
        for seed in range(15):
            rows, need = _plan(100 + seed)
            last_rem = None
            for b in range(11 + need - 3, 11 + need + 4):
                res, tag = _call(rows, b, 11), f"bud={seed}/{b - 11 - need}"
                self.assertEqual(res["fits"], b >= 11 + need, tag)
                if last_rem is not None:
                    self.assertGreaterEqual(res["remaining_bytes"], last_rem, tag)
                last_rem = res["remaining_bytes"]

    def test_prior_monotonic(self):
        for seed in range(15):
            rows, need = _plan(200 + seed)
            budget = 20 + need
            for prior in range(15, 26):
                res = _call(rows, budget, prior)
                self.assertEqual(res["fits"], prior <= 20, f"pri={seed}/{prior}")

    def test_prior_exceeding_budget_fails_even_when_all_reused(self):
        for seed in range(10):
            rows, need = _plan(300 + seed, states=(STATES[1],))
            self.assertEqual(need, 0)
            self.assertIs(_call(rows, 50, 50)["fits"], True, f"eq={seed}")
            self.assertIs(_call(rows, 50, 51)["fits"], False, f"ex={seed}")

    def test_permutation_invariance(self):
        for seed in range(25):
            rows, need = _plan(400 + seed)
            base = _call(rows, need + 9, 4)
            rng = random.Random(seed)
            for k in range(3):
                perm = rows[:]
                rng.shuffle(perm)
                self.assertEqual(_call(perm, need + 9, 4), base, f"perm={seed}/{k}")

    def test_alias_not_double_counted(self):
        for seed in range(30):
            rows, need = _plan(500 + seed)
            base = _call(rows, need + 3, 3)
            aliased = rows + [dict(rows[0], artifact=f"zqxalias{seed}")]
            res = _call(aliased, need + 3, 3)
            self.assertIs(res["fits"], True, f"alias={seed}")
            self.assertEqual(res["needed_bytes"], base["needed_bytes"], f"alias={seed}")

    def test_reuse_requires_verification(self):
        for seed in range(10):
            dx, dy = _digest(f"x{seed}"), _digest(f"y{seed}")
            for (present, verified), extra in zip(STATES, (50, 0, 50)):
                rows = [_row("zqxa", "wheel", dx, 100, False, False),
                        _row("zqxb", "weight", dy, 50, present, verified)]
                tag = f"reuse={seed}/{int(present)}{int(verified)}"
                res = _call(rows, 100 + extra, 0)
                self.assertEqual(res["needed_bytes"], 100 + extra, tag)
                self.assertIs(res["fits"], True, tag)

    def test_one_change_negatives(self):
        for name, mutate in sorted(NEGATIVES.items()):
            for seed in range(10):
                rows, _ = _plan(600 + seed)
                self.assertIs(_call(rows, 10**12, 0)["fits"], True, f"ctl={name}/{seed}")
                bad = copy.deepcopy(rows)
                mutate(bad)
                res = _call(bad, 10**12, 0)
                self.assertIs(res["fits"], False, f"neg={name}/{seed}")