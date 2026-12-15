"""Visual coverage readiness checks for synthetic, human-entered case screening.

AS-115 / M1 written readiness checks. Synthetic records only; no clinical meaning.

Interface
---------
coverage(slot, flags) -> {"state": str, "codes": list[str]}

slot   Exact, case-sensitive str in SLOTS ("A", "B", "C"). The slot set is an
       assumption for the manager to confirm; "C" is the extended variant.
flags  JSON object with exactly these keys:
         kidney_left, kidney_right, spleen -> object with exactly axial,
           coronal, sagittal; each value one of "complete", "incomplete",
           "unknown".
         Slot "C" only, additionally: chest, abdomen, pelvis (same three
           values) and defacing_preserved_chest, which must be JSON true.
state  "reject" if anything is malformed, missing, extra, contradictory,
       incomplete or an attempted signoff; otherwise "pending" if any value
       is "unknown"; otherwise "ready_for_manager". No inference is made and
       ready_for_manager is not approval; this module never signs off.
codes  Sorted, de-duplicated members of CODES. Input text is never echoed.

Pure and deterministic; stdlib only; inputs are never mutated.
"""

import copy
import unittest

SLOTS = ("A", "B", "C")
ORGANS = ("kidney_left", "kidney_right", "spleen")
VIEWS = ("axial", "coronal", "sagittal")
REGIONS = ("chest", "abdomen", "pelvis")
DEFACING = "defacing_preserved_chest"
STATUSES = ("complete", "incomplete", "unknown")
SIGNOFF_KEYS = frozenset({
    "approved", "approval", "approve", "signoff", "sign_off", "signed_off",
    "auto_signoff", "auto_approve", "manager_approved", "ready",
    "ready_for_manager", "state", "verdict",
})
CODES = frozenset({
    "E_AUTO_SIGNOFF", "E_CONTRADICTORY_FLAGS", "E_DEFACING_INVALID",
    "E_DEFACING_NOT_AFFIRMED", "E_FIELD_MISSING", "E_FIELD_UNEXPECTED",
    "E_FLAGS_NOT_OBJECT", "E_INCOMPLETE", "E_KEY_NOT_STRING",
    "E_SLOT_INVALID", "E_VALUE_INVALID", "E_VIEW_MISSING",
    "E_VIEW_UNEXPECTED", "E_VIEWS_NOT_OBJECT", "P_UNKNOWN",
})


def _key_codes(obj, allowed, missing_code, extra_code):
    codes = set()
    for key in obj:
        if type(key) is not str:
            codes.add("E_KEY_NOT_STRING")
        elif key not in allowed:
            signoff = key.strip().lower() in SIGNOFF_KEYS
            codes.add("E_AUTO_SIGNOFF" if signoff else extra_code)
    for key in allowed:
        if key not in obj:
            codes.add(missing_code)
    return codes


def _status(value, codes):
    if type(value) is not str or value not in STATUSES:
        codes.add("E_VALUE_INVALID")
        return None
    if value == "incomplete":
        codes.add("E_INCOMPLETE")
    elif value == "unknown":
        codes.add("P_UNKNOWN")
    return value


def _result(codes):
    ordered = sorted(codes)
    if any(code.startswith("E_") for code in ordered):
        state = "reject"
    elif ordered:
        state = "pending"
    else:
        state = "ready_for_manager"
    return {"state": state, "codes": ordered}


def coverage(slot, flags):
    """Classify one synthetic coverage record; see module docstring."""
    if type(slot) is not str or slot not in SLOTS:
        return _result({"E_SLOT_INVALID"})
    if type(flags) is not dict:
        return _result({"E_FLAGS_NOT_OBJECT"})
    extended = slot == "C"
    allowed = ORGANS + (REGIONS + (DEFACING,) if extended else ())
    codes = _key_codes(flags, allowed, "E_FIELD_MISSING", "E_FIELD_UNEXPECTED")
    for organ in ORGANS:
        if organ not in flags:
            continue
        views = flags[organ]
        if type(views) is not dict:
            codes.add("E_VIEWS_NOT_OBJECT")
            continue
        codes |= _key_codes(views, VIEWS, "E_VIEW_MISSING", "E_VIEW_UNEXPECTED")
        for view in VIEWS:
            if view in views:
                _status(views[view], codes)
    if extended:
        chest = None
        for region in REGIONS:
            if region in flags:
                value = _status(flags[region], codes)
                if region == "chest":
                    chest = value
        if DEFACING in flags:
            mark = flags[DEFACING]
            if type(mark) is not bool:
                codes.add("E_DEFACING_INVALID")
            elif mark is False:
                codes.add("E_DEFACING_NOT_AFFIRMED")
            elif chest == "incomplete":
                codes.add("E_CONTRADICTORY_FLAGS")
    return _result(codes)


def _views(value="complete"):
    return {view: value for view in VIEWS}


def _base():
    return {organ: _views() for organ in ORGANS}


def _ext():
    flags = _base()
    flags.update({region: "complete" for region in REGIONS})
    flags[DEFACING] = True
    return flags


class CoverageTests(unittest.TestCase):
    def check(self, slot, flags, state, *codes):
        result = coverage(slot, flags)
        self.assertEqual(result["state"], state)
        for code in codes:
            self.assertIn(code, result["codes"])
        self.assertTrue(set(result["codes"]) <= CODES)
        self.assertEqual(result["codes"], sorted(set(result["codes"])))
        return result

    def test_ready_all_slots(self):
        for slot in ("A", "B"):
            self.assertEqual(coverage(slot, _base()),
                             {"state": "ready_for_manager", "codes": []})
        self.assertEqual(coverage("C", _ext()),
                         {"state": "ready_for_manager", "codes": []})

    def test_unknown_stays_pending(self):
        for slot, make in (("A", _base), ("B", _base), ("C", _ext)):
            flags = make()
            flags["spleen"]["coronal"] = "unknown"
            self.assertEqual(coverage(slot, flags),
                             {"state": "pending", "codes": ["P_UNKNOWN"]})
        flags = _ext()
        flags["pelvis"] = "unknown"
        self.check("C", flags, "pending", "P_UNKNOWN")

    def test_incomplete_rejects_even_with_unknown(self):
        flags = _base()
        flags["kidney_left"]["axial"] = "incomplete"
        flags["kidney_right"]["sagittal"] = "unknown"
        self.check("A", flags, "reject", "E_INCOMPLETE", "P_UNKNOWN")
        flags = _ext()
        flags["abdomen"] = "incomplete"
        self.check("C", flags, "reject", "E_INCOMPLETE")

    def test_invalid_slots(self):
        for slot in ("D", "c", " C", "", None, 3, ["C"], {"C": 1}, True):
            self.assertEqual(coverage(slot, _ext()),
                             {"state": "reject", "codes": ["E_SLOT_INVALID"]})

    def test_flags_not_object(self):
        for flags in (None, [], "complete", 1, True, [_base()]):
            self.check("A", flags, "reject", "E_FLAGS_NOT_OBJECT")

    def test_empty_and_missing(self):
        self.check("A", {}, "reject", "E_FIELD_MISSING")
        flags = _base()
        del flags["spleen"]
        self.check("B", flags, "reject", "E_FIELD_MISSING")
        flags = _base()
        flags["kidney_right"] = {}
        self.check("A", flags, "reject", "E_VIEW_MISSING")
        flags = _base()
        del flags["kidney_left"]["sagittal"]
        self.check("A", flags, "reject", "E_VIEW_MISSING")
        for region in REGIONS + (DEFACING,):
            flags = _ext()
            del flags[region]
            self.check("C", flags, "reject", "E_FIELD_MISSING")

    def test_extra_fields_never_pass(self):
        flags = _base()
        flags["liver"] = _views()
        self.check("A", flags, "reject", "E_FIELD_UNEXPECTED")
        flags = _base()
        flags["spleen"]["oblique"] = "complete"
        self.check("A", flags, "reject", "E_VIEW_UNEXPECTED")
        flags = _base()
        flags.update({r: "complete" for r in REGIONS})
        flags[DEFACING] = True
        self.check("A", flags, "reject", "E_FIELD_UNEXPECTED")
        flags = _base()
        flags[7] = "x"
        self.check("B", flags, "reject", "E_KEY_NOT_STRING")

    def test_attempted_automatic_signoff(self):
        for key in ("approved", "Ready_For_Manager", "signoff", " STATE "):
            flags = _ext()
            flags[key] = True
            self.check("C", flags, "reject", "E_AUTO_SIGNOFF")
        flags = _base()
        flags["kidney_left"]["auto_signoff"] = True
        self.check("A", flags, "reject", "E_AUTO_SIGNOFF")

    def test_bad_values(self):
        for bad in ("Complete", "done", "", None, True, 1, [], {}):
            flags = _base()
            flags["spleen"]["axial"] = bad
            self.check("A", flags, "reject", "E_VALUE_INVALID")
            flags = _ext()
            flags["chest"] = bad
            self.check("C", flags, "reject", "E_VALUE_INVALID")
        for bad in (None, "complete", [], 1):
            flags = _base()
            flags["kidney_right"] = bad
            self.check("A", flags, "reject", "E_VIEWS_NOT_OBJECT")

    def test_defacing_strictly_affirmative(self):
        flags = _ext()
        flags[DEFACING] = False
        self.check("C", flags, "reject", "E_DEFACING_NOT_AFFIRMED")
        for bad in ("true", "yes", 1, 1.0, None, [True], {"v": True}):
            flags = _ext()
            flags[DEFACING] = bad
            self.check("C", flags, "reject", "E_DEFACING_INVALID")

    def test_contradictory_flags(self):
        flags = _ext()
        flags["chest"] = "unknown"
        self.check("C", flags, "pending", "P_UNKNOWN")
        flags["chest"] = "incomplete"
        self.check("C", flags, "reject", "E_CONTRADICTORY_FLAGS")

    def test_no_echo_and_deterministic(self):
        marker = "SYNTHETIC_MARKER_<script>"
        flags = _ext()
        flags[marker] = marker
        flags["spleen"]["axial"] = marker
        flags["spleen"][marker] = marker
        snapshot = copy.deepcopy(flags)
        first = coverage("C", flags)
        self.assertEqual(first, coverage("C", flags))
        self.assertEqual(flags, snapshot)
        self.assertNotIn("SYNTHETIC_MARKER", repr(first))
        self.assertNotIn("SYNTHETIC_MARKER", repr(coverage(marker, flags)))
