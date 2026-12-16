"""AS-013 | Hardened geometry and eligibility gates for one CT series.

Hardens the AS-011 module in place. Header fields only, synthetic metadata
only, no I/O, stdlib only.

Input is one dict per instance with plain values, as a header reader such
as pydicom would extract them later:
  SeriesInstanceUID, SOPInstanceUID, Modality, ImagePositionPatient [x,y,z],
  ImageOrientationPatient [6], PixelSpacing [2], Rows, Columns,
  SliceThickness (optional), FrameOfReferenceUID (optional),
  PatientAge (optional, DICOM AS such as "045Y").

gate(headers, expected_count) returns {"ok": bool, "reasons": [...],
"summary": {...}}. Reasons and summary are built only from fixed text and
validated numbers. They never contain UIDs, ages, arbitrary input strings or
raw exception text. The gate checks only completeness and geometric
regularity. It makes no anatomical or medical judgement, organ coverage
remains a visual check, and "ok" means nothing beyond geometry.
"""
import math
import re
import statistics

POS_TOL_MM = 0.01       # positions closer than this count as duplicates
SPACING_REL_TOL = 0.01  # step may differ from the median step by 1 %
SPACING_ABS_TOL = 0.05  # or by 0.05 mm, whichever is larger
GAP_FACTOR = 1.5        # a step this many times the median is a gap
ORIENT_TOL = 1e-4
PIXEL_TOL_MM = 1e-6
INPLANE_TOL_MM = 0.5    # slices must share in-plane origin within this
ADULT_YEARS = 18
MAX_ABS_MM = 1e5        # bound on every coordinate so products cannot overflow
MAX_MATRIX = 65535      # DICOM US range for Rows and Columns
MAX_INSTANCES = 10000   # bound on series size and on expected_count
MAX_UID_LEN = 64        # DICOM UI length limit

_AGE_RE = re.compile(r"([0-9]{3})([DWMY])", re.ASCII)


def _num(v, name):
    # Plain int or float only. bool is excluded because it is an int subclass.
    # float() on a huge int raises OverflowError, which we turn into a fixed
    # message so no value ever reaches the result.
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"{name} must have finite numbers")
    try:
        f = float(v)
    except (OverflowError, ValueError, TypeError):
        raise ValueError(f"{name} must have finite numbers") from None
    if not math.isfinite(f) or abs(f) > MAX_ABS_MM:
        raise ValueError(f"{name} must have finite numbers")
    return f


def _vec(value, n, name):
    if not isinstance(value, (list, tuple)) or len(value) != n:
        raise ValueError(f"{name} must have {n} numbers")
    return [_num(v, name) for v in value]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _uid(v):
    """Normalised UID string, or None when missing, blank or malformed."""
    # Exact str type keeps hashing and comparison under our control.
    if type(v) is not str:
        return None
    s = v.strip(" \t\r\n\x00")
    return s if 0 < len(s) <= MAX_UID_LEN else None


def _pos_int(v, upper):
    return type(v) is int and 1 <= v <= upper


def _varies(vecs, tol):
    # Spread per component, not distance to the first item, so the verdict
    # does not depend on which instance happens to come first.
    return any(max(v[i] for v in vecs) - min(v[i] for v in vecs) > tol
               for i in range(len(vecs[0])))


def _orthonormal(o):
    row, col = o[:3], o[3:]
    return (abs(_dot(row, row) - 1) <= 1e-3 and abs(_dot(col, col) - 1) <= 1e-3
            and abs(_dot(row, col)) <= 1e-3)


def age_years(value):
    """DICOM AS to whole years, or None when absent or malformed.

    Days and weeks are converted conservatively: weeks become days, and days
    are divided by 366, so a record near the 18 year boundary is rounded
    down and treated as not adult rather than wrongly accepted.
    """
    if not isinstance(value, str):
        return None
    m = _AGE_RE.fullmatch(value.strip())
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    if unit == "Y":
        return n
    if unit == "M":
        return n // 12
    days = n * 7 if unit == "W" else n
    return days // 366


def _fail(reasons):
    return dict(ok=False, reasons=list(reasons), summary={})


def gate(headers, expected_count):
    # Last resort guard: any unforeseen failure in a malformed input becomes a
    # fixed reason. The exception object is deliberately not inspected.
    try:
        return _gate(headers, expected_count)
    except Exception:
        return _fail(["unreadable header: unexpected structure"])


def _gate(headers, expected_count):
    if not isinstance(headers, (list, tuple)) or not headers:
        return _fail(["no instances"])
    if len(headers) > MAX_INSTANCES:
        return _fail(["too many instances for one series"])
    if not all(isinstance(h, dict) for h in headers):
        return _fail(["unreadable header: instance is not a mapping"])

    # Collect every structural problem across all instances, then report them
    # sorted, so the message is identical for any input order.
    problems = set()
    orient, pos, px = [], [], []
    fields = (("ImageOrientationPatient", 6, "orientation", orient),
              ("ImagePositionPatient", 3, "position", pos),
              ("PixelSpacing", 2, "pixel spacing", px))
    for h in headers:
        for key, n, name, out in fields:
            try:
                out.append(_vec(h.get(key), n, name))
            except ValueError as e:  # our own fixed messages only
                problems.add(str(e))
        if _uid(h.get("SeriesInstanceUID")) is None:
            problems.add("series UID missing, blank or malformed")
        if _uid(h.get("SOPInstanceUID")) is None:
            problems.add("instance UID missing, blank or malformed")
    if problems:
        return _fail(["unreadable header: " + "; ".join(sorted(problems))])

    n = len(headers)
    reasons = []
    if n == 1:
        reasons.append("single instance is not a series")
    if not _pos_int(expected_count, MAX_INSTANCES):
        # Never echo a malformed value; huge ints cannot even be printed safely.
        reasons.append("expected count is malformed")
    elif n != expected_count:
        reasons.append(f"instance count {n} differs from expected {expected_count}")
    if len({_uid(h.get("SeriesInstanceUID")) for h in headers}) != 1:
        reasons.append("instances from more than one series")
    if len({_uid(h.get("SOPInstanceUID")) for h in headers}) != n:
        reasons.append("duplicate instance UIDs")
    if not all(type(m) is str and m == "CT" for m in (h.get("Modality") for h in headers)):
        reasons.append("modality is not CT throughout")

    # Validate types before building a set, so unhashable values cannot raise.
    dims = [(h.get("Rows"), h.get("Columns")) for h in headers]
    matrix = (None, None)
    if not all(_pos_int(r, MAX_MATRIX) and _pos_int(c, MAX_MATRIX) for r, c in dims):
        reasons.append("matrix size is invalid")
    elif len(set(dims)) != 1:
        reasons.append("matrix size varies")
    else:
        matrix = dims[0]

    if any(v <= 0 for p in px for v in p):
        reasons.append("pixel spacing is not positive")
    elif _varies(px, PIXEL_TOL_MM):
        reasons.append("pixel spacing varies")

    frames = [h.get("FrameOfReferenceUID") for h in headers]
    # Absent throughout is accepted for this synthetic geometry step. Once any
    # instance supplies one, all must carry the same nonblank value.
    if any(f is not None for f in frames):
        ids = {_uid(f) for f in frames}
        if None in ids or len(ids) != 1:
            reasons.append("frame of reference missing or inconsistent")

    if not all(_orthonormal(o) for o in orient):
        reasons.append("orientation is not orthonormal")
        return dict(ok=False, reasons=reasons, summary={})
    if _varies(orient, ORIENT_TOL):
        reasons.append("orientation varies between slices")

    # Canonical reference independent of order: the lexicographically
    # smallest orientation. All are within ORIENT_TOL when this passes.
    ref = list(min(tuple(o) for o in orient))
    row, col = ref[:3], ref[3:]
    normal = _cross(row, col)
    z = sorted(_dot(p, normal) for p in pos)
    inplane = [(_dot(p, row), _dot(p, col)) for p in pos]
    if _varies(inplane, INPLANE_TOL_MM):
        reasons.append("slice origins shift within the plane")

    steps = [b - a for a, b in zip(z, z[1:])]
    summary = dict(instances=n, rows=matrix[0], columns=matrix[1],
                   pixel_spacing_mm=list(min(tuple(p) for p in px)))
    if any(s < POS_TOL_MM for s in steps):
        reasons.append("duplicate slice positions")
    real = [s for s in steps if s >= POS_TOL_MM]
    if real:
        med = statistics.median(real)
        tol = max(SPACING_REL_TOL * med, SPACING_ABS_TOL)
        gaps = sum(s > GAP_FACTOR * med for s in real)
        if gaps:
            reasons.append(f"{gaps} gap(s) between slices")
        elif any(abs(s - med) > tol for s in real):
            reasons.append("slice spacing is not uniform")
        summary.update(spacing_mm=round(med, 4), extent_mm=round(z[-1] - z[0], 2))
    elif n > 1:
        reasons.append("no distinct slice positions")

    # Thickness is optional. Present values must be finite and positive. The
    # summary keeps the AS-011 shape: None when absent throughout, the value
    # when present and equal throughout, omitted otherwise.
    given = [t for t in (h.get("SliceThickness") for h in headers) if t is not None]
    thick = []
    try:
        thick = [_num(t, "slice thickness") for t in given]
        if any(t <= 0 for t in thick):
            raise ValueError("slice thickness")
    except ValueError:
        thick = None
        reasons.append("slice thickness is invalid")
    if not given:
        summary["slice_thickness_mm"] = None
    elif thick and len(thick) == n and max(thick) - min(thick) <= PIXEL_TOL_MM:
        summary["slice_thickness_mm"] = min(thick)

    ages = {age_years(h.get("PatientAge")) for h in headers}
    if len(ages) != 1 or None in ages:
        reasons.append("age unknown or inconsistent")
    elif next(iter(ages)) < ADULT_YEARS:
        reasons.append("not an adult record")
    return dict(ok=not reasons, reasons=reasons, summary=summary)