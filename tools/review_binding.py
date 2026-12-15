"""AS-169: bind synthetic visual-review evidence to its provenance.

Assumptions (synthetic specification only):
- digest, config_hash and every output digest are lowercase 64-char hex strings.
- Each view record is a mapping with exactly these fields: view, source_digest,
  config_hash, output_digest, index, extent and binding. Any other key, including
  case variants or identity-like keys, is rejected as a hidden field.
- binding = record_binding(...) over every other field. A record whose label was
  changed or reordered without recomputing it is reported as stale.
- index is an int (not bool) with 0 <= index < extent <= MAX_EXTENT.
- List order is irrelevant. Results are canonical by view name.
- Errors never echo input values.
- This verifies provenance only. It makes no claim about coverage or content.
"""
import hashlib
import hmac
import re
import unittest
from collections.abc import Mapping, Sequence

VIEWS = ("axial", "coronal", "sagittal")
FIELDS = frozenset({"view", "source_digest", "config_hash", "output_digest",
                    "index", "extent", "binding"})
MAX_EXTENT = 4096
MAX_RECORDS = 8
_HEX = re.compile(r"[0-9a-f]{64}")


class ReviewBindingError(ValueError):
    """Safe, value-free provenance error."""


def _hex(value, name):
    if not isinstance(value, str) or not _HEX.fullmatch(value):
        raise ReviewBindingError(f"invalid {name}")
    return value


def _int(value, name):
    if type(value) is not int:
        raise ReviewBindingError(f"invalid {name} type")
    return value


def record_binding(view, source_digest, config_hash, output_digest, index, extent):
    parts = ("as169-view-v1", view, source_digest, config_hash, output_digest,
             str(index), str(extent))
    return hashlib.sha256("\x1f".join(parts).encode("ascii")).hexdigest()


def _check_record(rec, digest, config_hash):
    if not isinstance(rec, Mapping):
        raise ReviewBindingError("record must be a mapping")
    keys = set(rec.keys())
    if any(not isinstance(k, str) for k in keys):
        raise ReviewBindingError("non-string field name")
    if keys - FIELDS:
        raise ReviewBindingError("unexpected or hidden field")
    if FIELDS - keys:
        raise ReviewBindingError("missing required field")
    view = rec["view"]
    if not isinstance(view, str) or view not in VIEWS:
        raise ReviewBindingError("unknown view name")
    if not hmac.compare_digest(_hex(rec["source_digest"], "record source"), digest):
        raise ReviewBindingError("source mismatch")
    if not hmac.compare_digest(_hex(rec["config_hash"], "record config"), config_hash):
        raise ReviewBindingError("configuration mismatch")
    out = _hex(rec["output_digest"], "output digest")
    if out in (digest, config_hash):
        raise ReviewBindingError("output digest aliases an input")
    extent = _int(rec["extent"], "extent")
    index = _int(rec["index"], "index")
    if not 1 <= extent <= MAX_EXTENT:
        raise ReviewBindingError("extent out of bounds")
    if not 0 <= index < extent:
        raise ReviewBindingError("index out of bounds")
    expected = record_binding(view, digest, config_hash, out, index, extent)
    if not hmac.compare_digest(_hex(rec["binding"], "binding"), expected):
        raise ReviewBindingError("stale or reordered view binding")
    return view, out, index, extent, expected


def bind_review(digest, view_records, config_hash):
    _hex(digest, "source digest")
    _hex(config_hash, "config hash")
    if digest == config_hash:
        raise ReviewBindingError("source and config digests must differ")
    if isinstance(view_records, (str, bytes, Mapping)) or not isinstance(view_records, Sequence):
        raise ReviewBindingError("view records must be a sequence")
    if len(view_records) > MAX_RECORDS:
        raise ReviewBindingError("too many view records")
    by_view, outputs = {}, set()
    for rec in view_records:
        view, out, index, extent, binding = _check_record(rec, digest, config_hash)
        if view in by_view:
            raise ReviewBindingError("duplicate view evidence")
        if out in outputs:
            raise ReviewBindingError("output digest reused across views")
        outputs.add(out)
        by_view[view] = (view, out, index, extent, binding)
    if set(by_view) != set(VIEWS):
        raise ReviewBindingError("missing view evidence")
    ordered = tuple(by_view[v] for v in VIEWS)
    review = hashlib.sha256("|".join(r[4] for r in ordered).encode("ascii")).hexdigest()
    return {
        "source_digest": digest,
        "config_hash": config_hash,
        "views": tuple(r[:4] for r in ordered),
        "review_digest": review,
        "scope": "provenance-only",
    }


SRC, CFG = "a" * 64, "b" * 64
OUTS = {"axial": "c" * 64, "coronal": "d" * 64, "sagittal": "e" * 64}


def _rec(view, rebind=True, **over):
    r = {"view": view, "source_digest": SRC, "config_hash": CFG,
         "output_digest": OUTS[view], "index": 3, "extent": 10}
    r.update({k: v for k, v in over.items() if k != "binding"})
    if rebind:
        r["binding"] = record_binding(r["view"], r["source_digest"], r["config_hash"],
                                      r["output_digest"], r["index"], r["extent"])
    if "binding" in over:
        r["binding"] = over["binding"]
    return r


def _all():
    return [_rec(v) for v in VIEWS]


class BindReviewTests(unittest.TestCase):
    def err(self, records, msg, digest=SRC, cfg=CFG):
        with self.assertRaises(ReviewBindingError) as ctx:
            bind_review(digest, records, cfg)
        self.assertIn(msg, str(ctx.exception))
        return ctx.exception

    def test_valid_binding(self):
        res = bind_review(SRC, _all(), CFG)
        self.assertEqual([v[0] for v in res["views"]], list(VIEWS))
        self.assertEqual(res["scope"], "provenance-only")

    def test_list_order_irrelevant(self):
        recs = _all()
        a = bind_review(SRC, recs, CFG)
        b = bind_review(SRC, list(reversed(recs)), CFG)
        self.assertEqual(a, b)

    def test_swapped_labels_are_stale(self):
        recs = _all()
        recs[0]["view"], recs[1]["view"] = "coronal", "axial"
        self.err(recs, "stale")

    def test_tampered_index_is_stale(self):
        recs = _all()
        recs[2]["index"] = 4
        self.err(recs, "stale")

    def test_missing_view(self):
        self.err(_all()[:2], "missing view")

    def test_duplicate_view(self):
        self.err(_all() + [_rec("axial", output_digest="f" * 64)], "duplicate view")

    def test_reused_output_with_fresh_binding(self):
        recs = _all()
        recs[1] = _rec("coronal", output_digest=OUTS["axial"])
        self.err(recs, "reused")

    def test_output_aliases_input(self):
        recs = _all()
        recs[0] = _rec("axial", output_digest=SRC)
        self.err(recs, "aliases")

    def test_source_and_config_mismatch(self):
        recs = _all()
        recs[0] = _rec("axial", source_digest="9" * 64)
        self.err(recs, "source mismatch")
        recs = _all()
        recs[2] = _rec("sagittal", config_hash="8" * 64)
        self.err(recs, "configuration mismatch")

    def test_index_and_extent_bounds(self):
        for over, msg in (({"index": 10}, "index out"), ({"index": -1}, "index out"),
                          ({"extent": 0}, "extent out"),
                          ({"extent": MAX_EXTENT + 1}, "extent out"),
                          ({"index": True}, "index type"), ({"extent": 5.0}, "extent type")):
            recs = _all()
            recs[0] = _rec("axial", **over)
            self.err(recs, msg)

    def test_hidden_identity_fields(self):
        for key in ("patient_id", "View", "operator"):
            recs = _all()
            recs[1][key] = "synthetic-x"
            self.err(recs, "hidden field")
        recs = _all()
        recs[0][1] = "x"
        self.err(recs, "non-string")

    def test_missing_field(self):
        recs = _all()
        del recs[2]["binding"]
        self.err(recs, "missing required")

    def test_errors_do_not_echo_values(self):
        recs = _all()
        recs[0]["view"] = "SECRET-LABEL"
        exc = self.err(recs, "unknown view")
        self.assertNotIn("SECRET", str(exc))

    def test_bad_inputs(self):
        self.err("abc", "sequence")
        self.err({"axial": 1}, "sequence")
        self.err(_all(), "invalid source", digest="A" * 64)
        self.err(_all(), "must differ", cfg=SRC)
        self.err([1, 2, 3], "mapping")
        self.err(_all() * 3, "too many")


if __name__ == "__main__":
    unittest.main()