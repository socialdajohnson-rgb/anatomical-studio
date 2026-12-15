"""AS-105 synthetic intake gate combiner.

assess() validates its inputs and then calls three manager-injected gates in a
fixed order: identity, geometry, pixels. It stops at the first gate that
fails. On success it reports eligibility for a separate visual review only.
The result is never a clinical or acceptance decision.

Input refusal (stage "input"):
  * plan is not a Mapping, or plan["count"] is missing or is not a strict
    positive int (bool rejected);
  * headers is not a non-text Sequence whose len() equals count;
  * budget_bytes is not a strict positive int (bool rejected).

Gate failure (stage set to that gate) happens when the gate:
  * raises an Exception (exception text is discarded and never exposed);
  * returns a non-dict;
  * returns a dict whose "ok" is not exactly True (forged truthy values fail).
BaseException subclasses that are not Exception, such as KeyboardInterrupt
and SystemExit, propagate.

The pixels gate must also report "required_bytes" as a strict int with
0 < required_bytes <= budget_bytes.

The return value is always exactly
  {"ok": bool, "stage": str, "required_bytes": int}
with required_bytes set to 0 on failure. No raw gate fields are forwarded.
Headers and pixel buffers are passed by reference and are never copied.
"""
from collections.abc import Mapping, Sequence
import unittest


def _fail(stage):
    return {"ok": False, "stage": stage, "required_bytes": 0}


def _strict_pos_int(value):
    return type(value) is int and value > 0


def _call_gate(gate, *args):
    try:
        result = gate(*args)
    except Exception:
        return None
    if type(result) is not dict or result.get("ok") is not True:
        return None
    return result


def assess(plan, headers, allowed_syntaxes, budget_bytes, *,
           identity, geometry, pixels):
    """Run the intake gates in order and return the combined decision."""
    if not isinstance(plan, Mapping) or not _strict_pos_int(budget_bytes):
        return _fail("input")
    try:
        count = plan["count"]
    except Exception:
        return _fail("input")
    if not _strict_pos_int(count):
        return _fail("input")
    if isinstance(headers, (str, bytes, bytearray)) or not isinstance(headers, Sequence):
        return _fail("input")
    try:
        if len(headers) != count:
            return _fail("input")
    except Exception:
        return _fail("input")
    if _call_gate(identity, plan, headers) is None:
        return _fail("identity")
    if _call_gate(geometry, headers, count) is None:
        return _fail("geometry")
    result = _call_gate(pixels, headers, allowed_syntaxes, budget_bytes)
    if result is None:
        return _fail("pixels")
    required = result.get("required_bytes")
    if not _strict_pos_int(required) or required > budget_bytes:
        return _fail("pixels")
    return {"ok": True, "stage": "visual_review", "required_bytes": required}


class _Halt(BaseException):
    pass


class AssessRegressionTest(unittest.TestCase):
    KEYS = {"ok", "stage", "required_bytes"}

    def setUp(self):
        self.calls = []
        self.plan = {"count": 2, "series": "SYN-1"}
        self.headers = [{"id": "h0", "buf": bytearray(4)}, {"id": "h1", "buf": bytearray(4)}]
        self.syntaxes = ("syn-a",)

    def gate(self, name, result=None, exc=None):
        def stub(*args):
            self.calls.append((name, args))
            if exc is not None:
                raise exc
            return {"ok": True} if result is None else result
        return stub

    def run_assess(self, plan=None, headers=None, budget=100, **over):
        gates = {"identity": self.gate("identity"),
                 "geometry": self.gate("geometry"),
                 "pixels": self.gate("pixels", {"ok": True, "required_bytes": 8, "raw": "x"})}
        gates.update(over)
        out = assess(self.plan if plan is None else plan,
                     self.headers if headers is None else headers,
                     self.syntaxes, budget, **gates)
        self.assertEqual(set(out), self.KEYS)
        return out

    def names(self):
        return [name for name, _ in self.calls]

    def test_success_order_args_and_no_copies(self):
        out = self.run_assess()
        self.assertEqual(out, {"ok": True, "stage": "visual_review", "required_bytes": 8})
        self.assertEqual(self.names(), ["identity", "geometry", "pixels"])
        self.assertIs(self.calls[0][1][0], self.plan)
        self.assertIs(self.calls[0][1][1], self.headers)
        self.assertEqual(self.calls[1][1][1], 2)
        self.assertIs(self.calls[2][1][0][0]["buf"], self.headers[0]["buf"])
        self.assertEqual(self.calls[2][1][1:], (self.syntaxes, 100))

    def test_required_equal_to_budget_accepted(self):
        px = self.gate("pixels", {"ok": True, "required_bytes": 100})
        self.assertTrue(self.run_assess(pixels=px)["ok"])

    def test_bad_counts_refused_before_gates(self):
        for plan in ({}, {"count": True}, {"count": 0}, {"count": -2},
                     {"count": 2.0}, {"count": "2"}, {"count": 3}, [("count", 2)]):
            self.calls.clear()
            self.assertEqual(self.run_assess(plan=plan), _fail("input"), plan)
            self.assertEqual(self.calls, [])

    def test_bad_headers_refused(self):
        for headers in ("ab", b"ab", iter([1, 2]), {1: 1, 2: 2}, [1]):
            self.assertEqual(self.run_assess(headers=headers), _fail("input"))
        self.assertEqual(self.calls, [])

    def test_bad_budget_refused(self):
        for budget in (0, -1, True, 10.0, "100", None):
            self.assertEqual(self.run_assess(budget=budget), _fail("input"))
        self.assertEqual(self.calls, [])

    def test_identity_exception_hidden_and_stops(self):
        out = self.run_assess(identity=self.gate("identity", exc=ValueError("SECRET-PHI")))
        self.assertEqual(out, _fail("identity"))
        self.assertNotIn("SECRET", repr(out))
        self.assertEqual(self.names(), ["identity"])

    def test_forged_and_malformed_ok_values(self):
        for bad in ({"ok": 1}, {"ok": "True"}, {"ok": False}, {}, None,
                    [("ok", True)], type("D", (dict,), {})(ok=True)):
            self.calls.clear()
            out = self.run_assess(geometry=self.gate("geometry", bad))
            self.assertEqual(out, _fail("geometry"), bad)
            self.assertEqual(self.names(), ["identity", "geometry"])

    def test_pixels_byte_checks(self):
        for bad in ({"ok": True}, {"ok": True, "required_bytes": 0},
                    {"ok": True, "required_bytes": -8},
                    {"ok": True, "required_bytes": True},
                    {"ok": True, "required_bytes": 8.0},
                    {"ok": True, "required_bytes": 101}):
            self.assertEqual(self.run_assess(pixels=self.gate("pixels", bad)),
                             _fail("pixels"), bad)

    def test_pixels_exception_hidden(self):
        out = self.run_assess(pixels=self.gate("pixels", exc=MemoryError("buf@0xdead")))
        self.assertEqual(out, _fail("pixels"))
        self.assertNotIn("dead", repr(out))

    def test_non_callable_gate_fails_at_stage(self):
        self.assertEqual(self.run_assess(identity=None), _fail("identity"))

    def test_base_exception_propagates(self):
        with self.assertRaises(_Halt):
            self.run_assess(geometry=self.gate("geometry", exc=_Halt()))
        self.assertEqual(self.names(), ["identity", "geometry"])
        with self.assertRaises(KeyboardInterrupt):
            self.run_assess(pixels=self.gate("pixels", exc=KeyboardInterrupt()))

    def test_raw_fields_not_exposed(self):
        idg = self.gate("identity", {"ok": True, "patient": "SYN-NAME"})
        out = self.run_assess(identity=idg)
        self.assertNotIn("SYN-NAME", repr(out))
        self.assertNotIn("raw", out)