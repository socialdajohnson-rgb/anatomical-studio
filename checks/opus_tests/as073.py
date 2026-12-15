import unittest, itertools, math, copy, json, random

LABELS = ("left", "right", "top", "front")
STRUCT = ("kidney_left", "kidney_right", "spleen")
KEYS = {"passed", "max_landmark_mm", "max_face_mm", "reason"}
TOL = 0.5
EPS = 2.0 ** -40  # exactly representable nudge; any rounding of distances would hide it
BASE = {"left": [0.0, 0.0, 0.0], "right": [40.0, 0.0, 0.0],
        "front": [0.0, 40.0, 0.0], "top": [10.0, 10.0, 30.0]}
# Nearly flat but clearly nondegenerate (|6V| = 400 mm^3): top sits 0.25 mm off the base plane.
FLAT = {"left": [0.0, 0.0, 0.0], "right": [40.0, 0.0, 0.0],
        "front": [0.0, 40.0, 0.0], "top": [10.0, 10.0, 0.25]}
# Short left->right segment (|6V| = 112.5 mm^3) so a reversal needs only 0.25 mm moves.
SWAP = {"left": [0.0, 0.0, 0.0], "right": [0.125, 0.25, 0.0],
        "front": [0.0, 30.0, 0.0], "top": [0.0, 0.0, 30.0]}


def base(pts=None):
    b = {"kidney_left": [10.0, 30.0, -20.0, 0.0, 5.0, 25.0],
         "kidney_right": [-30.0, -10.0, -20.0, 0.0, 5.0, 25.0],
         "spleen": [15.0, 35.0, 10.0, 30.0, 20.0, 40.0]}
    return {"points": copy.deepcopy(pts or BASE), "bounds": b}


def run(ref, cand):
    return subject.compare_geometry(ref, cand)  # noqa: F821 (injected by manager)


def sub(a, b): return [a[i] - b[i] for i in range(3)]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]


def vol(p):  # independent 6x signed volume; only its sign is compared
    l = p["left"]
    return dot(sub(p["right"], l), cross(sub(p["front"], l), sub(p["top"], l)))


def oracle(ref, cand):
    rp, cp = ref["points"], cand["points"]
    orient = (vol(rp) > 0) == (vol(cp) > 0)
    lr = dot(sub(rp["right"], rp["left"]), sub(cp["right"], cp["left"])) > 0
    d = max(math.dist(rp[k], cp[k]) for k in LABELS)
    f = max(abs(a - b) for s in STRUCT for a, b in zip(ref["bounds"][s], cand["bounds"][s]))
    return orient, lr, d, f


def apply(pts, m, about, shift):
    out = {}
    for k, v in pts.items():
        r = sub(v, about)
        out[k] = [sum(m[i][j] * r[j] for j in range(3)) + about[i] + shift[i] for i in range(3)]
    return out


def rot(axis, ang):
    n = math.sqrt(dot(axis, axis)); x, y, z = (a / n for a in axis)
    c, s = math.cos(ang), math.sin(ang); t = 1 - c
    return [[t*x*x+c, t*x*y-s*z, t*x*z+s*y], [t*x*y+s*z, t*y*y+c, t*y*z-s*x],
            [t*x*z-s*y, t*y*z+s*x, t*z*z+c]]


def cyc(pts, k):  # cyclic axis permutation = proper rotation
    return {n: v[k:] + v[:k] for n, v in pts.items()}


def json_safe(res):
    try:
        json.dumps(res, allow_nan=False); return True
    except (TypeError, ValueError):
        return False


class Base(unittest.TestCase):
    def refused(self, ref, cand, tag):
        try:
            res = run(ref, cand)
        except ValueError:
            return  # ambiguity: contract says "refuse" without fixing raise vs passed=False
        self.assertIs(res["passed"], False, tag)


class ControlShape(Base):
    def test_identity_control(self):
        ref, cand = base(), base(); snap = copy.deepcopy((ref, cand))
        res = run(ref, cand)
        self.assertEqual(set(res), KEYS, "c0 keys")
        self.assertIs(res["passed"], True, "c0")
        self.assertEqual((res["max_landmark_mm"], res["max_face_mm"]), (0, 0), "c0")
        self.assertIsInstance(res["reason"], str, "c0")
        self.assertTrue(json_safe(res), "c0 json")
        self.assertEqual((ref, cand), snap, "c0 mutated")
        self.assertEqual(run(ref, cand), res, "c0 nondeterministic")
        moved = base(); moved["points"]["top"][0] += 0.25
        self.assertEqual(run(base(), moved)["reason"], res["reason"], "c1 reason not fixed")


class LandmarkThreshold(Base):
    def test_each_point_axis_exact(self):
        for k, ax, sg in itertools.product(LABELS, range(3), (1.0, -1.0)):
            for extra, want in ((0.0, True), (EPS, False)):
                cand = base(); cand["points"][k][ax] += sg * (0.5 + extra)
                with self.subTest(f"p:{k}{ax}{sg:+.0f}{int(want)}"):
                    res = run(base(), cand)
                    self.assertIs(res["passed"], want)
                    if want:
                        self.assertEqual(res["max_landmark_mm"], 0.5)

    def test_euclidean_not_per_axis(self):
        for i, (t, want, d) in enumerate((([0.375, 0.5, 0.0], False, 0.625),
                                          ([0.25, 0.25, 0.25], True, math.sqrt(0.1875)))):
            cand = base(apply(BASE, [[1, 0, 0], [0, 1, 0], [0, 0, 1]], [0] * 3, t))
            res = run(base(), cand)
            self.assertIs(res["passed"], want, f"e{i}")
            self.assertTrue(math.isclose(res["max_landmark_mm"], d, rel_tol=1e-12), f"e{i}")


class FaceThreshold(Base):
    def test_each_face_exact(self):
        for si, j, sg in itertools.product(range(3), range(6), (1.0, -1.0)):
            for extra, want in ((0.0, True), (EPS, False)):
                cand = base(); cand["bounds"][STRUCT[si]][j] += sg * (0.5 + extra)
                with self.subTest(f"f:{si}{j}{sg:+.0f}{int(want)}"):
                    res = run(base(), cand)
                    self.assertIs(res["passed"], want)
                    self.assertEqual(res["max_landmark_mm"], 0)
                    if want:
                        self.assertEqual(res["max_face_mm"], 0.5)


class Orientation(Base):
    def test_adversarial_controls_pass(self):
        lifted = copy.deepcopy(FLAT); lifted["top"][2] = 0.5
        for i, (r, c) in enumerate(((FLAT, FLAT), (SWAP, SWAP), (FLAT, lifted))):
            for k in range(3):  # assumes nonzero volume of this size is nondegenerate
                self.assertIs(run(base(cyc(r, k)), base(cyc(c, k)))["passed"], True, f"a{i}{k}")

    def test_tiny_reflections_and_reversals(self):
        mir = {n: [v[0], v[1], 0.25 - v[2]] for n, v in FLAT.items()}  # mirror in z=0.125
        flip = copy.deepcopy(FLAT); flip["top"][2] = -0.25  # top moves exactly 0.5
        rev = copy.deepcopy(SWAP); rev["left"] = [0.0, 0.25, 0.0]; rev["right"] = [0.125, 0.0, 0.0]
        lab = copy.deepcopy(SWAP); lab["left"], lab["right"] = lab["right"], lab["left"]
        for i, (r, c) in enumerate(((FLAT, flip), (FLAT, mir), (SWAP, rev), (SWAP, lab))):
            for k in range(3):
                ref, cand = base(cyc(r, k)), base(cyc(c, k)); tag = f"r{i}{k}"
                o, l, d, _ = oracle(ref, cand)
                self.assertTrue(d <= TOL and not (o and l), tag + " fixture")
                if i == 2:
                    self.assertTrue(o and not l, tag + " fixture: isolates dot test")
                self.refused(ref, cand, tag)

    def test_large_proper_rotation_is_reported(self):
        cand = base({n: [v[0], -v[2], v[1]] for n, v in BASE.items()})  # 90 deg about x
        res = run(base(), cand)
        self.assertIs(res["passed"], False, "g0")
        self.assertTrue(math.isclose(res["max_landmark_mm"], oracle(base(), cand)[2]), "g0")


class Generative(Base):
    def test_random_transforms(self):
        rng = random.Random(7303); npass = 0
        ident = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        for i in range(180):
            kind = i % 6
            while True:
                p = {k: [rng.uniform(-30, 30) for _ in range(3)] for k in LABELS}
                if abs(vol(p)) > 2000 and math.dist(p["left"], p["right"]) > 5:
                    break
            ref, cand = base(p), base(p)
            c = [sum(v[j] for v in p.values()) / 4 for j in range(3)]
            if kind == 0:
                t = [rng.uniform(-0.45, 0.45) for _ in range(3)]
                cand["points"] = apply(p, ident, c, t)
                cand["bounds"] = {s: [v + t[j // 2] for j, v in enumerate(b)]
                                  for s, b in ref["bounds"].items()}
            elif kind == 1:
                ax = [rng.gauss(0, 1) for _ in range(3)]
                cand["points"] = apply(p, rot(ax, rng.uniform(-0.03, 0.03)), c, [0] * 3)
            elif kind == 2:
                n = [rng.gauss(0, 1) for _ in range(3)]; s = math.sqrt(dot(n, n)); n = [a / s for a in n]
                m = [[(i_ == j) - 2 * n[i_] * n[j] for j in range(3)] for i_ in range(3)]
                cand["points"] = apply(p, m, c, [0] * 3)
            elif kind == 3:
                cand["points"] = apply(p, [[-1, 0, 0], [0, -1, 0], [0, 0, -1]], c, [0] * 3)
            elif kind == 4:
                cand["points"]["left"], cand["points"]["right"] = p["right"][:], p["left"][:]
            else:
                k = LABELS[rng.randrange(4)]
                cand["points"][k] = [v + rng.uniform(-0.4, 0.4) for v in p[k]]
            o, l, d, f = oracle(ref, cand); tag = f"g{i}k{kind}"
            if not (o and l):
                self.refused(ref, cand, tag); continue
            if abs(d - TOL) < 1e-9 or abs(f - TOL) < 1e-9:
                continue  # too close to the bound for an independent float oracle
            res = run(ref, cand); want = d <= TOL and f <= TOL; npass += want
            self.assertIs(res["passed"], want, tag)
            self.assertTrue(math.isclose(res["max_landmark_mm"], d, rel_tol=1e-9, abs_tol=1e-12), tag)
            self.assertTrue(math.isclose(res["max_face_mm"], f, rel_tol=1e-9, abs_tol=1e-12), tag)
        self.assertGreater(npass, 10, "generator sanity")


MUT = [lambda d: d["points"].pop("top"),
       lambda d: d["points"].__setitem__("back", [1.0, 2.0, 3.0]),
       lambda d: d["points"].__setitem__("top", [10.0, 10.0]),
       lambda d: d["points"]["top"].append(1.0),
       lambda d: d["points"]["top"].__setitem__(2, float("nan")),
       lambda d: d["points"]["top"].__setitem__(0, float("inf")),
       lambda d: d["points"]["top"].__setitem__(1, True),  # "strict": bool assumed not a number
       lambda d: d["points"]["top"].__setitem__(1, "10"),
       lambda d: d["points"]["top"].__setitem__(1, None),
       lambda d: d["points"]["top"].__setitem__(2, 0.0),  # coplanar -> degenerate
       lambda d: d["points"].__setitem__("right", [0.0, 0.0, 0.0]),
       lambda d: d["bounds"].pop("spleen"),
       lambda d: d["bounds"].__setitem__("liver", [0.0, 1.0, 0.0, 1.0, 0.0, 1.0]),
       lambda d: d["bounds"]["spleen"].pop(),
       lambda d: d["bounds"]["spleen"].__setitem__(1, 15.0),  # zero extent
       lambda d: d["bounds"]["kidney_left"].__setitem__(4, 30.0),  # zmin > zmax
       lambda d: d["bounds"]["kidney_right"].__setitem__(3, float("-inf")),
       lambda d: d.pop("bounds"),
       lambda d: d.__setitem__("points", list(d["points"].values()))]


class Malformed(Base):
    def test_one_change_negatives(self):
        for (i, m), side in itertools.product(enumerate(MUT), (0, 1)):
            pair = [base(), base()]; m(pair[side])
            with self.subTest(f"m{i}{'rc'[side]}"), self.assertRaises(ValueError):
                run(*pair)
        with self.subTest("m_top"), self.assertRaises(ValueError):
            run(base(), [1.0])

    def test_overflow_safe(self):  # finite huge values: either ValueError or a JSON-safe result
        far = base(); far["points"]["left"] = [1e308, -1e308, 1e308]
        huge = {n: [v * 1e200 for v in c] for n, c in BASE.items()}
        wide = base(); wide["bounds"]["spleen"] = [-1.7e308, 1.7e308, 10.0, 30.0, 20.0, 40.0]
        for i, (r, c) in enumerate(((base(), far), (base(huge), base(huge)), (wide, copy.deepcopy(wide)))):
            try:
                res = run(r, c)
            except ValueError:
                continue
            self.assertTrue(json_safe(res), f"o{i}")
            if i == 0:
                self.assertIs(res["passed"], False, "o0")