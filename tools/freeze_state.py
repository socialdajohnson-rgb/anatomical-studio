"""Synthetic case-freeze rule checker for AS-031 (public pilot readiness component).

This module implements ``assess_freeze(events)``, a pure, deterministic state
machine that checks whether a list of strictly-shaped synthetic event dicts
obeys the case freeze rules:

* Start with zero selection. Three distinct series, cases "A", "B" and "C",
  must each be selected exactly once, each with a distinct 64-character
  lowercase hex source digest, before any development.
* Only "A" and "B" may be developed. Both must be developed before a freeze.
  "C" is the reserved held-out case and is never developed.
* A freeze records a 64-character lowercase hex version. Each freeze version
  must be new: a version used by any earlier freeze is refused.
* A score event is accepted only when it names the exact current freeze
  version and the exact source selected for that case. Each case is scored
  at most once per repeat (1 and 2), so a complete freeze has six runs.
* A revision is accepted only when a freeze is current. It discards all
  scored runs, requires redevelopment of A and B, and requires a new,
  distinct freeze. If C had been scored under the revised freeze, C is
  permanently flagged as exposed, and any later attempt to score C as a new
  unseen result is refused.

Return value (always JSON-safe, exactly five keys)::

    {"ok": bool, "reason": str, "completed_runs": int,
     "reserved_exposed": bool, "next_stage": str}

``ok`` is True only when every event was accepted. Reason codes on success
are "complete", "in_progress" or "blocked_reserved_exposed". On the first
invalid event the machine fails closed: ``ok`` is False, ``reason`` is a
fixed code, ``completed_runs`` is 0 and ``next_stage`` is "halted". Reason
codes and stages are fixed strings; no digest, version, source or other
input value is ever echoed into the result.

Next stages: "select", "develop", "freeze", "score", "complete",
"blocked_reserved_exposed" (valid, but completion is impossible because only
exposed C runs remain), and "halted" (failure).

Limitations:

* This is a rule checker for synthetic bookkeeping only. It performs no IO,
  verifies no real artefact, and cannot tell whether a digest corresponds to
  any actual content; a hex string is only checked for shape.
* It trusts event order as given; it has no clock, signatures or
  provenance, so it cannot detect fabricated or reordered logs.
* Exposure is inferred only from score events present in the input. C
  exposure through any channel not represented as an event is invisible.
* Once C is exposed there is no event that can select a replacement
  reserved series; such a workflow is out of scope and reports
  "blocked_reserved_exposed".
* A revision with no current freeze is refused ("nothing_to_revise") rather
  than treated as a no-op; this is a deliberate fail-closed choice.
* Input is capped at 10000 events; longer inputs are refused.
* Not clinical software. It gives no clinical advice and must never be fed
  patient data. Examples and tests use fabricated values only.

Tests live in the isolated ``AssessFreezeTests`` class; execution is left to
the manager (no ``__main__`` runner is included).
"""

from __future__ import annotations

import json
import unittest
from typing import Any

_HEX_CHARS = frozenset("0123456789abcdef")
_ALL_CASES = ("A", "B", "C")
_DEVELOPABLE = frozenset({"A", "B"})
_REPEATS = (1, 2)
_ALL_RUNS = frozenset((c, r) for c in _ALL_CASES for r in _REPEATS)
_MAX_EVENTS = 10000

_SHAPES = {
    "select": frozenset({"kind", "case", "source"}),
    "develop": frozenset({"kind", "case"}),
    "freeze": frozenset({"kind", "version"}),
    "score": frozenset({"kind", "case", "repeat", "version", "source"}),
    "revise": frozenset({"kind"}),
}


class _Reject(Exception):
    """Internal fail-closed signal carrying a fixed reason code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _is_digest(value: Any) -> bool:
    return (
        type(value) is str
        and len(value) == 64
        and all(ch in _HEX_CHARS for ch in value)
    )


def _check_shape(event: Any) -> str:
    if type(event) is not dict:
        raise _Reject("invalid_event")
    kind = event.get("kind")
    if type(kind) is not str or kind not in _SHAPES:
        raise _Reject("invalid_event")
    if set(event.keys()) != _SHAPES[kind]:
        raise _Reject("invalid_event")
    if "case" in event:
        case = event["case"]
        allowed = _DEVELOPABLE if kind == "develop" else _ALL_CASES
        if type(case) is not str or case not in allowed:
            raise _Reject("invalid_event")
    if "source" in event and not _is_digest(event["source"]):
        raise _Reject("invalid_event")
    if "version" in event and not _is_digest(event["version"]):
        raise _Reject("invalid_event")
    if "repeat" in event:
        repeat = event["repeat"]
        if type(repeat) is not int or repeat not in _REPEATS:
            raise _Reject("invalid_event")
    return kind


class _State:
    def __init__(self) -> None:
        self.sources: dict[str, str] = {}
        self.developed: set[str] = set()
        self.freeze: str | None = None
        self.past_freezes: set[str] = set()
        self.scored: set[tuple[str, int]] = set()
        self.exposed = False

    def select(self, event: dict) -> None:
        case, source = event["case"], event["source"]
        if case in self.sources:
            raise _Reject("duplicate_selection")
        if source in self.sources.values():
            raise _Reject("duplicate_source")
        self.sources[case] = source

    def develop(self, event: dict) -> None:
        if len(self.sources) != len(_ALL_CASES):
            raise _Reject("selection_incomplete")
        if self.freeze is not None:
            raise _Reject("change_after_freeze")
        case = event["case"]
        if case in self.developed:
            raise _Reject("duplicate_development")
        self.developed.add(case)

    def do_freeze(self, event: dict) -> None:
        if len(self.sources) != len(_ALL_CASES):
            raise _Reject("selection_incomplete")
        if self.freeze is not None:
            raise _Reject("already_frozen")
        if self.developed != set(_DEVELOPABLE):
            raise _Reject("development_incomplete")
        version = event["version"]
        if version in self.past_freezes or version in self.sources.values():
            raise _Reject("freeze_not_new")
        self.freeze = version
        self.past_freezes.add(version)

    def score(self, event: dict) -> None:
        case = event["case"]
        if case == "C" and self.exposed:
            raise _Reject("reserved_exposed")
        if self.freeze is None:
            raise _Reject("not_frozen")
        version = event["version"]
        if version != self.freeze:
            if version in self.past_freezes:
                raise _Reject("stale_freeze")
            raise _Reject("version_mismatch")
        if self.sources.get(case) != event["source"]:
            raise _Reject("source_mismatch")
        key = (case, event["repeat"])
        if key in self.scored:
            raise _Reject("duplicate_score")
        self.scored.add(key)

    def revise(self) -> None:
        if self.freeze is None:
            raise _Reject("nothing_to_revise")
        if any(case == "C" for case, _ in self.scored):
            self.exposed = True
        self.scored = set()
        self.developed = set()
        self.freeze = None

    def stage(self) -> str:
        if len(self.sources) != len(_ALL_CASES):
            return "select"
        if self.freeze is None:
            return "freeze" if self.developed == set(_DEVELOPABLE) else "develop"
        if self.scored == _ALL_RUNS:
            return "complete"
        remaining = _ALL_RUNS - self.scored
        if self.exposed and all(case == "C" for case, _ in remaining):
            return "blocked_reserved_exposed"
        return "score"


def _result(ok: bool, reason: str, completed: int, exposed: bool, stage: str) -> dict:
    return {
        "ok": bool(ok),
        "reason": str(reason),
        "completed_runs": int(completed),
        "reserved_exposed": bool(exposed),
        "next_stage": str(stage),
    }


def assess_freeze(events: Any) -> dict:
    """Evaluate synthetic freeze events; see module docstring for rules."""
    state = _State()
    if type(events) is not list:
        return _result(False, "invalid_input", 0, False, "halted")
    if len(events) > _MAX_EVENTS:
        return _result(False, "too_many_events", 0, False, "halted")
    try:
        for event in events:
            kind = _check_shape(event)
            if kind == "select":
                state.select(event)
            elif kind == "develop":
                state.develop(event)
            elif kind == "freeze":
                state.do_freeze(event)
            elif kind == "score":
                state.score(event)
            else:
                state.revise()
    except _Reject as rejection:
        return _result(False, rejection.code, 0, state.exposed, "halted")
    except Exception:  # defensive: any unexpected failure fails closed
        return _result(False, "internal_error", 0, state.exposed, "halted")
    stage = state.stage()
    if stage == "complete":
        reason = "complete"
    elif stage == "blocked_reserved_exposed":
        reason = "blocked_reserved_exposed"
    else:
        reason = "in_progress"
    return _result(True, reason, len(state.scored), state.exposed, stage)


class AssessFreezeTests(unittest.TestCase):
    """Isolated tests using fabricated synthetic digests only."""

    SRC = {"A": "a1" * 32, "B": "b2" * 32, "C": "c3" * 32}
    V1 = "f1" * 32
    V2 = "f2" * 32
    V3 = "f3" * 32

    def sel(self, case: str, source: str | None = None) -> dict:
        return {"kind": "select", "case": case, "source": source or self.SRC[case]}

    def dev(self, case: str) -> dict:
        return {"kind": "develop", "case": case}

    def frz(self, version: str) -> dict:
        return {"kind": "freeze", "version": version}

    def scr(self, case: str, repeat: int, version: str, source: str | None = None) -> dict:
        return {
            "kind": "score",
            "case": case,
            "repeat": repeat,
            "version": version,
            "source": source or self.SRC[case],
        }

    def setup_events(self) -> list:
        return [self.sel("A"), self.sel("B"), self.sel("C"), self.dev("A"), self.dev("B")]

    def six(self, version: str, cases: tuple = _ALL_CASES) -> list:
        return [self.scr(c, r, version) for c in cases for r in _REPEATS]

    def assertFail(self, events: list, code: str) -> dict:
        result = assess_freeze(events)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], code)
        self.assertEqual(result["completed_runs"], 0)
        self.assertEqual(result["next_stage"], "halted")
        return result

    def assertNoLeak(self, result: dict) -> None:
        text = json.dumps(result)
        for digest in list(self.SRC.values()) + [self.V1, self.V2, self.V3]:
            self.assertNotIn(digest, text)
            self.assertNotIn(digest[:16], text)

    def test_valid_six_runs(self) -> None:
        result = assess_freeze(self.setup_events() + [self.frz(self.V1)] + self.six(self.V1))
        self.assertEqual(
            result,
            {"ok": True, "reason": "complete", "completed_runs": 6,
             "reserved_exposed": False, "next_stage": "complete"},
        )
        self.assertNoLeak(result)

    def test_stages_progress(self) -> None:
        self.assertEqual(assess_freeze([])["next_stage"], "select")
        self.assertEqual(assess_freeze(self.setup_events()[:3])["next_stage"], "develop")
        self.assertEqual(assess_freeze(self.setup_events())["next_stage"], "freeze")
        partial = assess_freeze(self.setup_events() + [self.frz(self.V1), self.scr("A", 1, self.V1)])
        self.assertEqual((partial["reason"], partial["completed_runs"], partial["next_stage"]),
                         ("in_progress", 1, "score"))

    def test_selection_rules(self) -> None:
        self.assertFail([self.sel("A"), self.sel("A")], "duplicate_selection")
        self.assertFail([self.sel("A"), self.sel("A", "d4" * 32)], "duplicate_selection")
        self.assertFail([self.sel("A"), self.sel("B", self.SRC["A"])], "duplicate_source")
        self.assertFail(self.setup_events() + [self.sel("C", "d4" * 32)], "duplicate_selection")
        self.assertFail([self.sel("A"), self.sel("B"), self.dev("A")], "selection_incomplete")

    def test_development_and_freeze_order(self) -> None:
        base = self.setup_events()[:3]
        self.assertFail(base + [self.dev("A"), self.frz(self.V1)], "development_incomplete")
        self.assertFail(base + [self.dev("A"), self.dev("A")], "duplicate_development")
        self.assertFail(self.setup_events() + [self.frz(self.V1), self.dev("A")], "change_after_freeze")
        self.assertFail(self.setup_events() + [self.frz(self.V1), self.frz(self.V2)], "already_frozen")
        self.assertFail([self.frz(self.V1)], "selection_incomplete")

    def test_premature_c(self) -> None:
        self.assertFail(self.setup_events()[:3] + [self.dev("C")], "invalid_event")
        self.assertFail(self.setup_events() + [self.scr("C", 1, self.V1)], "not_frozen")
        self.assertFail([self.scr("C", 1, self.V1)], "not_frozen")

    def test_revision_before_c(self) -> None:
        events = (self.setup_events() + [self.frz(self.V1)] + self.six(self.V1, ("A", "B"))
                  + [{"kind": "revise"}])
        mid = assess_freeze(events)
        self.assertEqual((mid["ok"], mid["completed_runs"], mid["next_stage"], mid["reserved_exposed"]),
                         (True, 0, "develop", False))
        self.assertFail(events + [self.frz(self.V2)], "development_incomplete")
        self.assertFail(events + [self.scr("A", 1, self.V1)], "not_frozen")
        done = assess_freeze(events + [self.dev("A"), self.dev("B"), self.frz(self.V2)] + self.six(self.V2))
        self.assertEqual((done["ok"], done["reason"], done["completed_runs"], done["reserved_exposed"]),
                         (True, "complete", 6, False))

    def test_revision_after_c(self) -> None:
        events = (self.setup_events() + [self.frz(self.V1), self.scr("C", 1, self.V1),
                                         {"kind": "revise"}, self.dev("A"), self.dev("B"),
                                         self.frz(self.V2)])
        mid = assess_freeze(events)
        self.assertTrue(mid["ok"])
        self.assertTrue(mid["reserved_exposed"])
        refused = self.assertFail(events + [self.scr("C", 1, self.V2)], "reserved_exposed")
        self.assertTrue(refused["reserved_exposed"])
        self.assertFail(events + [self.scr("C", 2, self.V2)], "reserved_exposed")
        blocked = assess_freeze(events + self.six(self.V2, ("A", "B")))
        self.assertEqual(
            blocked,
            {"ok": True, "reason": "blocked_reserved_exposed", "completed_runs": 4,
             "reserved_exposed": True, "next_stage": "blocked_reserved_exposed"},
        )
        again = events + [{"kind": "revise"}, self.dev("A"), self.dev("B"), self.frz(self.V3)]
        self.assertTrue(assess_freeze(again)["reserved_exposed"])
        self.assertFail(again + [self.scr("C", 1, self.V3)], "reserved_exposed")

    def test_stale_freeze(self) -> None:
        events = self.setup_events() + [self.frz(self.V1), {"kind": "revise"}, self.dev("A"), self.dev("B")]
        self.assertFail(events + [self.frz(self.V1)], "freeze_not_new")
        self.assertFail(events + [self.frz(self.V2), self.scr("A", 1, self.V1)], "stale_freeze")
        self.assertFail(self.setup_events() + [self.frz(self.V1), self.scr("A", 1, self.V2)],
                        "version_mismatch")
        self.assertFail(self.setup_events() + [self.frz(self.SRC["A"])], "freeze_not_new")
        self.assertFail([{"kind": "revise"}], "nothing_to_revise")

    def test_repeats(self) -> None:
        base = self.setup_events() + [self.frz(self.V1), self.scr("A", 1, self.V1)]
        self.assertFail(base + [self.scr("A", 1, self.V1)], "duplicate_score")
        self.assertFail(base + [self.scr("A", 3, self.V1)], "invalid_event")
        self.assertFail(base + [self.scr("A", 0, self.V1)], "invalid_event")
        bool_repeat = self.scr("A", 2, self.V1)
        bool_repeat["repeat"] = True
        self.assertFail(base + [bool_repeat], "invalid_event")
        str_repeat = self.scr("A", 2, self.V1)
        str_repeat["repeat"] = "2"
        self.assertFail(base + [str_repeat], "invalid_event")
        self.assertFail(self.setup_events() + [self.frz(self.V1)] + self.six(self.V1)
                        + [self.scr("B", 2, self.V1)], "duplicate_score")

    def test_missing_evidence(self) -> None:
        base = self.setup_events() + [self.frz(self.V1)]
        for key in ("source", "version", "repeat", "case"):
            event = self.scr("A", 1, self.V1)
            del event[key]
            self.assertFail(base + [event], "invalid_event")
        self.assertFail(base + [self.scr("A", 1, self.V1, self.SRC["B"])], "source_mismatch")
        self.assertFail(base + [self.scr("A", 1, self.V1, "e5" * 32)], "source_mismatch")
        self.assertFail([{"kind": "select", "case": "A"}], "invalid_event")
        self.assertFail(self.setup_events() + [{"kind": "freeze"}], "invalid_event")

    def test_strict_shapes(self) -> None:
        extra = self.sel("A")
        extra["note"] = "x"
        self.assertFail([extra], "invalid_event")
        self.assertFail([self.sel("A", "A1" * 32)], "invalid_event")
        self.assertFail([self.sel("A", "a1" * 31)], "invalid_event")
        self.assertFail([self.sel("A", "g1" * 32)], "invalid_event")
        self.assertFail([self.sel("D", "d4" * 32)], "invalid_event")
        self.assertFail([{"kind": "unknown"}], "invalid_event")
        self.assertFail(["select"], "invalid_event")
        self.assertFail([None], "invalid_event")
        self.assertFail([{"kind": "revise", "extra": 1}], "invalid_event")
        self.assertEqual(assess_freeze(None)["reason"], "invalid_input")
        self.assertEqual(assess_freeze(tuple())["reason"], "invalid_input")
        self.assertEqual(assess_freeze([{"kind": "revise"}] * (_MAX_EVENTS + 1))["reason"],
                         "too_many_events")

    def test_no_digest_leak_and_json_safe(self) -> None:
        cases = [
            self.setup_events() + [self.frz(self.V1)] + self.six(self.V1),
            self.setup_events() + [self.frz(self.V1), self.scr("A", 1, self.V2)],
            self.setup_events() + [self.frz(self.V1), self.scr("A", 1, self.V1, self.SRC["C"])],
            [self.sel("A"), self.sel("B", self.SRC["A"])],
        ]
        for events in cases:
            result = assess_freeze(events)
            self.assertEqual(set(result), {"ok", "reason", "completed_runs",
                                           "reserved_exposed", "next_stage"})
            self.assertEqual(json.loads(json.dumps(result)), result)
            self.assertNoLeak(result)

    def test_input_not_mutated(self) -> None:
        events = self.setup_events() + [self.frz(self.V1)] + self.six(self.V1)
        snapshot = json.dumps(events, sort_keys=True)
        assess_freeze(events)
        self.assertEqual(json.dumps(events, sort_keys=True), snapshot)