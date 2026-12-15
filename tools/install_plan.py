"""AS-030 setup allowance check for a local, offline install-plan review.

Public entry point: ``check_install_plan(items, budget_bytes, prior_bytes)``.

The function reviews a declared plan of artifacts and reports whether the
bytes still to be fetched fit in a byte budget. It does not install,
download, hash, open, stat or locate anything. It reasons only over the
values passed in, so every result is only as accurate as the declared plan.

Input contract
--------------
``items`` is a list or tuple of dicts. Each dict has exactly these keys:

* ``artifact``: an opaque safe slug. It matches
  ``[a-z0-9]([a-z0-9_-]{0,62}[a-z0-9])?``, so it has no dots, slashes,
  whitespace or uppercase letters.
* ``kind``: one of ``'wheel'``, ``'archive'`` or ``'weight'``.
* ``sha256``: exactly 64 lowercase hexadecimal characters.
* ``size``: a strict positive ``int``. Booleans are rejected. A missing or
  ``None`` size counts as an unknown size.
* ``present``: a strict ``bool``.
* ``verified``: a strict ``bool``. ``verified=True`` with ``present=False``
  is contradictory and is rejected.

``budget_bytes`` and ``prior_bytes`` are strict non-negative ``int`` values.

Semantics
---------
* A present artifact is reusable only if it is also verified. A present but
  unverified artifact, such as an old failed or partial attempt, is treated
  as needing a fresh fetch, so its size counts toward ``needed_bytes``.
* An identical repeated row is rejected (``duplicate_row``).
* Reusing an artifact name with a different digest, kind, size or state is
  rejected (``artifact_conflict``).
* The same digest declared with different sizes is rejected
  (``size_conflict``).
* Distinct names for identical content share a single transfer when kind,
  size, presence and verification match. Conflicting declarations fail
  with ``digest_conflict`` or ``size_conflict`` even if both appear reusable.
* ``remaining_bytes`` is ``budget_bytes - prior_bytes``, measured before any
  new work. It is clamped at 0 when prior usage already exceeds the budget
  or when the budget inputs are invalid.
* The plan fits when ``needed_bytes <= remaining_bytes``. An exact match
  with the cap fits.

Output
------
A dict with the keys ``fits`` (bool), ``needed_bytes`` (int),
``remaining_bytes`` (int), ``count`` (int) and ``reason`` (a safe code).
``count`` is the number of distinct accepted digests. When any item is
invalid, ``needed_bytes`` and ``count`` are 0 and ``fits`` is False. The
output never echoes artifact names, digests or individual row values.

Reason codes, in order of precedence
------------------------------------
``invalid_budget``, ``invalid_items``, ``invalid_field``, ``unknown_size``,
``inconsistent_state``, ``duplicate_row``, ``artifact_conflict``,
``size_conflict``, ``digest_conflict``, ``prior_exceeds_budget``,
``over_budget``, ``ok``.

Validation stops at the first invalid row, in input order. For that row,
field errors take precedence over cross-row conflicts.

Limitations
-----------
* The module does not check digests or sizes against real files. ``present``
  and ``verified`` are trusted as declared.
* There is no accounting for filesystem block overhead, temporary
  extraction space or decompression growth.
* A consumer must fetch each accepted digest at most once and meter actual
  payloads including failures. This estimate never discounts past transfers.
* All examples and tests use synthetic, fabricated values only. The code is
  not intended for, and provides no, clinical use.
"""

from __future__ import annotations

import re
import unittest

__all__ = ["check_install_plan"]

_SLUG_RE = re.compile(r"[a-z0-9](?:[a-z0-9_-]{0,62}[a-z0-9])?")
_SHA_RE = re.compile(r"[0-9a-f]{64}")
_KINDS = frozenset({"wheel", "archive", "weight"})
_KEYS = frozenset({"artifact", "kind", "sha256", "size", "present", "verified"})


def _strict_int(value: object) -> bool:
    return type(value) is int


def _strict_bool(value: object) -> bool:
    return type(value) is bool


def _result(fits: bool, needed: int, remaining: int, count: int, reason: str) -> dict:
    return {
        "fits": fits,
        "needed_bytes": needed,
        "remaining_bytes": remaining,
        "count": count,
        "reason": reason,
    }


def _row_error(row: object) -> str | None:
    """Return a safe error code for a single row, or None when it is valid."""
    if type(row) is not dict:
        return "invalid_field"
    keys = set(row.keys())
    if not keys <= _KEYS:
        return "invalid_field"
    if "size" not in keys or row.get("size") is None:
        if keys - {"size"} != _KEYS - {"size"}:
            return "invalid_field"
        return "unknown_size"
    if keys != _KEYS:
        return "invalid_field"

    artifact = row["artifact"]
    if type(artifact) is not str or _SLUG_RE.fullmatch(artifact) is None:
        return "invalid_field"
    kind = row["kind"]
    if type(kind) is not str or kind not in _KINDS:
        return "invalid_field"
    digest = row["sha256"]
    if type(digest) is not str or _SHA_RE.fullmatch(digest) is None:
        return "invalid_field"
    size = row["size"]
    if not _strict_int(size) or size <= 0:
        return "invalid_field"
    if not _strict_bool(row["present"]) or not _strict_bool(row["verified"]):
        return "invalid_field"
    if row["verified"] and not row["present"]:
        return "inconsistent_state"
    return None


def check_install_plan(items, budget_bytes, prior_bytes) -> dict:
    """Review a synthetic install plan against a byte budget without acting on it."""
    if (
        not _strict_int(budget_bytes)
        or not _strict_int(prior_bytes)
        or budget_bytes < 0
        or prior_bytes < 0
    ):
        return _result(False, 0, 0, 0, "invalid_budget")

    remaining = budget_bytes - prior_bytes
    remaining_clamped = remaining if remaining > 0 else 0

    if type(items) not in (list, tuple):
        return _result(False, 0, remaining_clamped, 0, "invalid_items")

    by_name: dict[str, tuple] = {}
    by_digest: dict[str, tuple] = {}
    needed = 0

    for row in items:
        error = _row_error(row)
        if error is not None:
            return _result(False, 0, remaining_clamped, 0, error)

        name = row["artifact"]
        digest = row["sha256"]
        size = row["size"]
        signature = (row["kind"], digest, size, row["present"], row["verified"])

        if name in by_name:
            code = "duplicate_row" if by_name[name] == signature else "artifact_conflict"
            return _result(False, 0, remaining_clamped, 0, code)

        by_name[name] = signature
        if digest in by_digest:
            known = by_digest[digest]
            if known != signature:
                code = "size_conflict" if known[2] != size else "digest_conflict"
                return _result(False, 0, remaining_clamped, 0, code)
            continue
        by_digest[digest] = signature

        if not (row["present"] and row["verified"]):
            needed += size

    count = len(by_digest)
    if remaining < 0:
        return _result(False, needed, 0, count, "prior_exceeds_budget")
    if needed > remaining:
        return _result(False, needed, remaining, count, "over_budget")
    return _result(True, needed, remaining, count, "ok")


class CheckInstallPlanTests(unittest.TestCase):
    """Synthetic-only tests. Execution is left to the manager."""

    @staticmethod
    def _digest(n: int) -> str:
        return format(n, "064x")

    def _row(self, name="syn-a", kind="wheel", n=1, size=100,
             present=False, verified=False) -> dict:
        return {
            "artifact": name,
            "kind": kind,
            "sha256": self._digest(n),
            "size": size,
            "present": present,
            "verified": verified,
        }

    # Basic behaviour

    def test_empty_plan_fits(self):
        out = check_install_plan([], 1000, 200)
        self.assertEqual(
            out,
            {"fits": True, "needed_bytes": 0, "remaining_bytes": 800,
             "count": 0, "reason": "ok"},
        )

    def test_output_has_only_aggregate_keys(self):
        out = check_install_plan([self._row()], 1000, 0)
        self.assertEqual(
            set(out),
            {"fits", "needed_bytes", "remaining_bytes", "count", "reason"},
        )
        self.assertNotIn(self._digest(1), repr(out))
        self.assertNotIn("syn-a", repr(out))

    # Verified reuse and old failed attempts

    def test_verified_present_is_reused(self):
        plan = [
            self._row("syn-a", n=1, size=500, present=True, verified=True),
            self._row("syn-b", n=2, size=300),
        ]
        out = check_install_plan(plan, 1000, 0)
        self.assertTrue(out["fits"])
        self.assertEqual(out["needed_bytes"], 300)
        self.assertEqual(out["count"], 2)

    def test_old_failed_attempt_present_unverified_is_refetched(self):
        plan = [self._row("syn-a", n=1, size=400, present=True, verified=False)]
        out = check_install_plan(plan, 1000, 0)
        self.assertEqual(out["needed_bytes"], 400)
        self.assertTrue(out["fits"])

    def test_old_failed_attempt_can_push_over_cap(self):
        plan = [
            self._row("syn-a", n=1, size=600, present=True, verified=False),
            self._row("syn-b", n=2, size=500),
        ]
        out = check_install_plan(plan, 1000, 0)
        self.assertFalse(out["fits"])
        self.assertEqual(out["reason"], "over_budget")
        self.assertEqual(out["needed_bytes"], 1100)

    def test_verified_but_absent_is_inconsistent(self):
        plan = [self._row(present=False, verified=True)]
        out = check_install_plan(plan, 1000, 0)
        self.assertFalse(out["fits"])
        self.assertEqual(out["reason"], "inconsistent_state")

    # Duplicates and conflicts

    def test_identical_duplicate_row_rejected(self):
        row = self._row()
        out = check_install_plan([row, dict(row)], 10_000, 0)
        self.assertFalse(out["fits"])
        self.assertEqual(out["reason"], "duplicate_row")
        self.assertEqual(out["needed_bytes"], 0)
        self.assertEqual(out["count"], 0)

    def test_same_name_different_digest_rejected(self):
        plan = [self._row("syn-a", n=1), self._row("syn-a", n=2)]
        self.assertEqual(
            check_install_plan(plan, 10_000, 0)["reason"], "artifact_conflict"
        )

    def test_same_name_different_state_rejected(self):
        plan = [
            self._row("syn-a", n=1, present=True, verified=True),
            self._row("syn-a", n=1),
        ]
        self.assertEqual(
            check_install_plan(plan, 10_000, 0)["reason"], "artifact_conflict"
        )

    def test_same_digest_two_names_not_double_counted(self):
        plan = [self._row("syn-a", n=7, size=100), self._row("syn-b", n=7, size=100)]
        out = check_install_plan(plan, 10_000, 0)
        self.assertTrue(out["fits"])
        self.assertEqual(out["reason"], "ok")
        self.assertEqual(out["needed_bytes"], 100)
        self.assertEqual(out["count"], 1)

    def test_same_digest_different_sizes_rejected(self):
        plan = [self._row("syn-a", n=7, size=100), self._row("syn-b", n=7, size=101)]
        self.assertEqual(
            check_install_plan(plan, 10_000, 0)["reason"], "size_conflict"
        )

    # Missing and invalid fields

    def test_missing_size_is_unknown(self):
        row = self._row()
        del row["size"]
        self.assertEqual(check_install_plan([row], 1000, 0)["reason"], "unknown_size")

    def test_none_size_is_unknown(self):
        self.assertEqual(
            check_install_plan([self._row(size=None)], 1000, 0)["reason"],
            "unknown_size",
        )

    def test_bool_and_nonpositive_sizes_rejected(self):
        for bad in (True, False, 0, -5, 1.0, "100"):
            with self.subTest(bad=bad):
                out = check_install_plan([self._row(size=bad)], 1000, 0)
                self.assertFalse(out["fits"])
                self.assertEqual(out["reason"], "invalid_field")

    def test_invalid_slug_kind_digest_and_flags(self):
        bad_rows = [
            self._row(name="Syn-A"),
            self._row(name="syn/a"),
            self._row(name="syn.a"),
            self._row(name="-syn"),
            self._row(name=""),
            self._row(kind="binary"),
            dict(self._row(), sha256="A" * 64),
            dict(self._row(), sha256="0" * 63),
            self._row(present=1),
            self._row(verified=None),
            dict(self._row(), extra=1),
        ]
        for row in bad_rows:
            with self.subTest(row=row):
                out = check_install_plan([row], 1000, 0)
                self.assertFalse(out["fits"])
                self.assertEqual(out["reason"], "invalid_field")

    def test_non_dict_row_and_non_list_items(self):
        self.assertEqual(check_install_plan(["x"], 1000, 0)["reason"], "invalid_field")
        self.assertEqual(check_install_plan(None, 1000, 0)["reason"], "invalid_items")
        self.assertEqual(
            check_install_plan({"a": 1}, 1000, 0)["reason"], "invalid_items"
        )

    # Budget edges

    def test_exact_cap_fits(self):
        plan = [self._row("syn-a", n=1, size=600), self._row("syn-b", n=2, size=200)]
        out = check_install_plan(plan, 1000, 200)
        self.assertTrue(out["fits"])
        self.assertEqual(out["needed_bytes"], 800)
        self.assertEqual(out["remaining_bytes"], 800)
        self.assertEqual(out["reason"], "ok")

    def test_one_byte_over_cap(self):
        plan = [self._row("syn-a", n=1, size=801)]
        out = check_install_plan(plan, 1000, 200)
        self.assertFalse(out["fits"])
        self.assertEqual(out["reason"], "over_budget")
        self.assertEqual(out["remaining_bytes"], 800)

    def test_prior_exceeds_budget(self):
        out = check_install_plan([], 1000, 1001)
        self.assertFalse(out["fits"])
        self.assertEqual(out["reason"], "prior_exceeds_budget")
        self.assertEqual(out["remaining_bytes"], 0)

    def test_prior_equal_to_budget_with_only_reuse_fits(self):
        plan = [self._row(size=50, present=True, verified=True)]
        out = check_install_plan(plan, 1000, 1000)
        self.assertTrue(out["fits"])
        self.assertEqual(out["needed_bytes"], 0)

    def test_invalid_budget_values(self):
        for budget, prior in ((True, 0), (1000, False), (-1, 0), (1000, -1),
                              (1000.0, 0), (None, 0)):
            with self.subTest(budget=budget, prior=prior):
                out = check_install_plan([], budget, prior)
                self.assertFalse(out["fits"])
                self.assertEqual(out["reason"], "invalid_budget")

    def test_invalid_item_beats_fitting_budget(self):
        plan = [self._row("syn-a", n=1, size=10), self._row(kind="other", n=2)]
        out = check_install_plan(plan, 10**9, 0)
        self.assertFalse(out["fits"])
        self.assertEqual(out["reason"], "invalid_field")