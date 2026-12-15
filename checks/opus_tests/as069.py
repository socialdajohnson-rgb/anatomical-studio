import unittest, itertools, math, copy, random

# Baseline synthetic inputs. Spacings and step are deliberately distinct, so a row/column swap is visible.
ORI = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
ORG = [1.0, 2.0, 3.0]
PS = [0.5, 2.0]  # contract: row spacing first, column spacing second
STEP = 3.0
FIDUCIALS = [(0, 0, 0), (3, 0, 0), (0, 5, 0), (0, 0, 7), (2, -1, 4), (-6, 9, 1)]  # asymmetric set


def _rot(a, b, c):
    # Analytic Rz(a)Ry(b)Rx(c). det=+1, so col0 x col1 == col2 without computing a cross product.
    ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
    u = [ca * cb, sa * cb, -sb]
    v = [ca * sb * sc - sa * cc, sa * sb * sc + ca * cc, cb * sc]
    n = [ca * sb * cc + sa * sc, sa * sb * cc - ca * sc, cb * cc]
    return u, v, n


def _lps(u, v, n, org, ps, step, idx):
    # Column index uses ps[1] along u. Row index uses ps[0] along v. Slice uses step along n.
    return [org[k] + idx[0] * ps[1] * u[k] + idx[1] * ps[0] * v[k] + idx[2] * step * n[k] for k in range(3)]


def _scene(l):
    return [-l[0] / 1000.0, -l[1] / 1000.0, l[2] / 1000.0]


def _close(a, b, tol):
    a, b = list(a), list(b)
    return len(a) == len(b) and all(math.isclose(x, y, rel_tol=0.0, abs_tol=tol) for x, y in zip(a, b))


def _col(aff, j):
    return [aff[i][j] for i in range(3)]


class ExactObliqueTests(unittest.TestCase):
    # Rational oblique frame u=(1,2,2)/3, v=(2,1,-2)/3, n=u x v=(-2,2,-1)/3. Values were worked out by hand.
    U = [1 / 3, 2 / 3, 2 / 3]
    V = [2 / 3, 1 / 3, -2 / 3]
    ORG = [10.0, -20.0, 30.0]

    def _aff(self):
        return subject.make_affine(self.U + self.V, list(self.ORG), [0.5, 2.0], 3.0)

    def test_affine_exact(self):
        aff = self._aff()
        self.assertEqual([len(r) for r in aff], [4, 4, 4, 4], "oblique:shape")
        self.assertTrue(_close(aff[3], [0, 0, 0, 1], 1e-12), "oblique:last_row")
        self.assertTrue(_close(_col(aff, 0), [2 / 3, 4 / 3, 4 / 3], 1e-9), "oblique:col0=u*colspacing")
        self.assertTrue(_close(_col(aff, 1), [1 / 3, 1 / 6, -1 / 3], 1e-9), "oblique:col1=v*rowspacing")
        self.assertTrue(_close(_col(aff, 2), [-2.0, 2.0, -1.0], 1e-9), "oblique:col2=n*step")
        self.assertTrue(_close(_col(aff, 3), self.ORG, 1e-9), "oblique:origin")

    def test_to_scene_exact(self):
        # LPS = origin + 6u + 3v + 3n = (12,-13,31) mm, which gives RAS metres (-0.012, 0.013, 0.031).
        got = subject.to_scene(self._aff(), [3, 6, 1])
        self.assertTrue(_close(got, [-0.012, 0.013, 0.031], 1e-12), "oblique:to_scene")

    def test_from_scene_exact(self):
        # The expected value is independent of to_scene, so an inverse pair that shares a bug cannot pass.
        got = subject.from_scene(self._aff(), [-0.012, 0.013, 0.031])
        self.assertTrue(_close(got, [3, 6, 1], 1e-9), "oblique:from_scene")

    def test_unit_index_steps(self):
        aff = self._aff()
        p0 = subject.to_scene(aff, [0, 0, 0])
        exp = {0: _scene([2 * x for x in self.U]), 1: _scene([0.5 * x for x in self.V]),
               2: _scene([-2.0, 2.0, -1.0])}
        for k, e in exp.items():
            idx = [0, 0, 0]
            idx[k] = 1
            d = [a - b for a, b in zip(subject.to_scene(aff, idx), p0)]
            self.assertTrue(_close(d, e, 1e-12), f"oblique:axis{k}_step")


class GenerativeRotationTests(unittest.TestCase):
    def test_random_rotations(self):
        rng = random.Random(69019)
        for k in range(40):
            u, v, n = _rot(*(rng.uniform(-math.pi, math.pi) for _ in range(3)))
            org = [rng.uniform(-200, 200) for _ in range(3)]
            r = rng.uniform(0.2, 2.0)
            ps = [r, r + rng.uniform(0.3, 1.0)]
            step = rng.uniform(0.5, 5.0)
            args = (u + v, org, ps, step)
            snap = copy.deepcopy(args)
            aff = subject.make_affine(*copy.deepcopy(args))
            self.assertEqual(copy.deepcopy(args), snap, f"rot#{k}:inputs")
            self.assertTrue(_close(_col(aff, 0), [ps[1] * x for x in u], 1e-7), f"rot#{k}:col0")
            self.assertTrue(_close(_col(aff, 1), [ps[0] * x for x in v], 1e-7), f"rot#{k}:col1")
            self.assertTrue(_close(_col(aff, 2), [step * x for x in n], 1e-7), f"rot#{k}:col2")
            self.assertTrue(_close(aff[3], [0, 0, 0, 1], 1e-12), f"rot#{k}:last_row")
            for j in range(2):
                idx = [rng.uniform(-50, 300) for _ in range(3)]
                exp = _scene(_lps(u, v, n, org, ps, step, idx))
                got = subject.to_scene(aff, list(idx))
                self.assertTrue(_close(got, exp, 1e-9), f"rot#{k}.{j}:to_scene")
                self.assertTrue(_close(subject.to_scene(aff, list(idx)), got, 0.0), f"rot#{k}.{j}:determinism")
                self.assertTrue(_close(subject.from_scene(aff, exp), idx, 1e-6), f"rot#{k}.{j}:from_scene")


class SignedPermutationTests(unittest.TestCase):
    def test_signed_axis_permutations(self):
        org, ps, step = [-11.0, 23.0, 5.0], [0.7, 1.3], 2.9
        count = 0
        for p in itertools.permutations(range(3)):
            parity = -1 if sum(p[i] > p[j] for i in range(3) for j in range(i + 1, 3)) % 2 else 1
            for s0, s1 in itertools.product((1.0, -1.0), repeat=2):
                u, v, n = [0.0] * 3, [0.0] * 3, [0.0] * 3
                u[p[0]], v[p[1]], n[p[2]] = s0, s1, s0 * s1 * parity  # e_p0 x e_p1 = parity * e_p2
                aff = subject.make_affine(u + v, list(org), list(ps), step)
                for f, idx in enumerate(FIDUCIALS):
                    exp = _scene(_lps(u, v, n, org, ps, step, idx))
                    tag = f"perm#{count}.f{f}"
                    self.assertTrue(_close(subject.to_scene(aff, list(idx)), exp, 1e-12), tag + ":to_scene")
                    self.assertTrue(_close(subject.from_scene(aff, exp), idx, 1e-9), tag + ":from_scene")
                count += 1
        self.assertEqual(count, 24)


def _neg_cases():
    def o(i, val):
        x = list(ORI); x[i] = val; return dict(o=x)
    t = 1e-3
    return {
        "u_scaled": dict(o=[1 + 1e-4, 0.0, 0.0, 0.0, 1.0, 0.0]),
        "v_skew": dict(o=[1.0, 0.0, 0.0, math.sin(t), math.cos(t), 0.0]),
        "parallel": dict(o=[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]),
        "zero_u": dict(o=[0.0, 0.0, 0.0, 0.0, 1.0, 0.0]),
        "ori_nan": o(2, float("nan")), "ori_bool": o(0, True), "ori_str": o(1, "0"),
        "ori_len5": dict(o=ORI[:5]), "ori_len7": dict(o=ORI + [0.0]),
        "origin_inf": dict(g=[1.0, float("inf"), 3.0]), "origin_len2": dict(g=[1.0, 2.0]),
        "origin_bool": dict(g=[1.0, False, 3.0]),
        "ps_zero_row": dict(p=[0.0, 2.0]), "ps_neg_col": dict(p=[0.5, -2.0]),
        "ps_nan": dict(p=[float("nan"), 2.0]), "ps_bool": dict(p=[True, 2.0]), "ps_len1": dict(p=[0.5]),
        "step_bool": dict(s=True), "step_inf": dict(s=float("inf")), "step_nan": dict(s=float("nan")),
    }


def _call(o=ORI, g=ORG, p=PS, s=STEP):
    return subject.make_affine(copy.deepcopy(o), copy.deepcopy(g), copy.deepcopy(p), s)


class MakeAffineRejectionTests(unittest.TestCase):
    # The contract names no exception type, so any Exception counts as a rejection.
    def test_control_accepts(self):
        aff = _call()
        self.assertTrue(_close(subject.to_scene(aff, [1, 2, 3]), [-0.003, -0.003, 0.012], 1e-12), "ctrl")
        _call(o=[1 + 1e-9, 0.0, 0.0, 0.0, 1.0, 0.0])  # inside the 1e-6 tolerance

    def test_one_change_negatives(self):
        for name, ch in _neg_cases().items():
            with self.subTest(case=name):
                with self.assertRaises(Exception, msg=name):
                    _call(**ch)

    def test_zero_step_never_usable(self):
        # Ambiguity: step 0 can be rejected by make_affine or as a degenerate basis by to_scene.
        try:
            aff = _call(s=0.0)
        except Exception:
            return
        with self.assertRaises(Exception, msg="step0:to_scene"):
            subject.to_scene(aff, [1, 2, 3])


class SceneRejectionTests(unittest.TestCase):
    def _bad(self, kind):
        aff = [list(r) for r in _call()]
        for i in range(3):
            aff[i][2] = -aff[i][2] if kind == "reflected" else aff[i][0]
        return aff

    def test_bad_bases(self):
        for kind in ("reflected", "degenerate"):
            aff = self._bad(kind)
            with self.assertRaises(Exception, msg=kind + ":to_scene"):
                subject.to_scene(aff, [1, 2, 3])
            with self.assertRaises(Exception, msg=kind + ":from_scene"):
                subject.from_scene(aff, [0.0, 0.0, 0.0])

    def test_nonfinite(self):
        aff = _call()
        cases = {"idx_nan": (subject.to_scene, [float("nan"), 0, 0]),
                 "idx_inf": (subject.to_scene, [0, float("inf"), 0]),
                 "idx_overflow": (subject.to_scene, [1e308, 0, 0]),
                 "xyz_inf": (subject.from_scene, [0.0, float("-inf"), 0.0]),
                 "xyz_nan": (subject.from_scene, [0.0, 0.0, float("nan")])}
        for name, (fn, arg) in cases.items():
            with self.subTest(case=name):
                with self.assertRaises(Exception, msg=name):
                    fn(aff, arg)