"""Synthetic 3D landmark round-trip geometry check for an offline art tool.

compare_geometry(reference, candidate) compares two synthetic models that
share one physical millimetre frame. Each model is a dict:

    {"points": {"left": [x, y, z], "right": [...], "top": [...],
                "front": [...]},
     "bounds": {"kidney_left": [xmin, xmax, ymin, ymax, zmin, zmax],
                "kidney_right": [...], "spleen": [...]}}

Synthetic example:
    >>> pts = {"left": [0, 0, 0], "right": [10, 0, 0],
    ...        "top": [0, 10, 0], "front": [0, 0, 10]}
    >>> box = [0, 1, 0, 1, 0, 1]
    >>> m = {"points": pts, "bounds": {"kidney_left": box,
    ...      "kidney_right": box, "spleen": box}}
    >>> compare_geometry(m, m)["reason"]
    'ok'

Result keys: passed (bool), max_landmark_mm (float), max_face_mm (float),
reason (one of: ok, reflection, left_right_reversal, landmark_tolerance,
face_tolerance). Checks run in that order; the first failure is reported.

Limitations: synthetic recreational geometry only, not clinical or patient
data. No registration or alignment is performed; inputs must already share
a frame. Tolerance is a fixed 0.5 mm, inclusive and unrounded. Degeneracy
uses a relative volume threshold. Malformed input or arithmetic overflow
raises ValueError with a fixed reason string.
"""

import math

POINT_LABELS = frozenset({"left", "right", "top", "front"})
BOUND_LABELS = frozenset({"kidney_left", "kidney_right", "spleen"})
TOLERANCE_MM = 0.5
_DEGENERATE_REL = 1e-9


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("invalid_number")
    try:
        result = float(value)
    except (OverflowError, ValueError, TypeError):
        raise ValueError("invalid_number") from None
    if not math.isfinite(result):
        raise ValueError("invalid_number")
    return result


def _vector(value, length):
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise ValueError("invalid_input")
    return tuple(_number(v) for v in value)


def _finite(value):
    if not math.isfinite(value):
        raise ValueError("numeric_overflow")
    return value


def _sub(a, b):
    return tuple(_finite(x - y) for x, y in zip(a, b))


def _dot(a, b):
    try:
        return _finite(math.fsum(_finite(x * y) for x, y in zip(a, b)))
    except OverflowError:
        raise ValueError("numeric_overflow") from None


def _signed_volume(points):
    o = points["left"]
    a, b, c = (_sub(points[k], o) for k in ("right", "top", "front"))
    cross = (
        _finite(b[1] * c[2] - b[2] * c[1]),
        _finite(b[2] * c[0] - b[0] * c[2]),
        _finite(b[0] * c[1] - b[1] * c[0]),
    )
    det = _dot(a, cross)
    labels = sorted(points)
    edge = max(
        _finite(math.hypot(*_sub(points[p], points[q])))
        for i, p in enumerate(labels) for q in labels[i + 1:]
    )
    scale = _finite(edge * edge * edge) if edge > 0 else 0.0
    if scale == 0.0 or abs(det) <= _DEGENERATE_REL * scale:
        raise ValueError("degenerate_tetrahedron")
    return det


def _parse(model):
    if not isinstance(model, dict) or set(model) != {"points","bounds"}:
        raise ValueError("invalid_input")
    points, bounds = model.get("points"), model.get("bounds")
    if not isinstance(points, dict) or not isinstance(bounds, dict):
        raise ValueError("invalid_input")
    if set(points) != POINT_LABELS or set(bounds) != BOUND_LABELS:
        raise ValueError("invalid_labels")
    pts = {k: _vector(v, 3) for k, v in points.items()}
    boxes = {}
    for name, raw in bounds.items():
        box = _vector(raw, 6)
        for i in (0, 2, 4):
            if not _finite(box[i + 1] - box[i]) > 0.0:
                raise ValueError("invalid_extent")
        boxes[name] = box
    return pts, boxes, _signed_volume(pts)


def compare_geometry(reference, candidate):
    """Compare candidate synthetic geometry to reference; see module doc."""
    ref_pts, ref_box, ref_vol = _parse(reference)
    cand_pts, cand_box, cand_vol = _parse(candidate)

    max_landmark = max(
        _finite(math.hypot(*_sub(cand_pts[k], ref_pts[k])))
        for k in sorted(POINT_LABELS)
    )
    max_face = max(
        _finite(abs(c - r))
        for k in sorted(BOUND_LABELS)
        for r, c in zip(ref_box[k], cand_box[k])
    )

    ref_axis = _sub(ref_pts["right"], ref_pts["left"])
    cand_axis = _sub(cand_pts["right"], cand_pts["left"])

    if (ref_vol > 0.0) != (cand_vol > 0.0):
        reason = "reflection"
    elif _dot(ref_axis, cand_axis) <= 0.0:
        reason = "left_right_reversal"
    elif not max_landmark <= TOLERANCE_MM:
        reason = "landmark_tolerance"
    elif not max_face <= TOLERANCE_MM:
        reason = "face_tolerance"
    else:
        reason = "ok"

    return {
        "passed": reason == "ok",
        "max_landmark_mm": float(max_landmark),
        "max_face_mm": float(max_face),
        "reason": reason,
    }
