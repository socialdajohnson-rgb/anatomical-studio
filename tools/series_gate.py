"""AS-011 | Geometry and eligibility gates for one CT series. Header fields only.

Input is one dict per instance with plain values, as a header reader such
as pydicom would extract them later:
  SeriesInstanceUID, SOPInstanceUID, Modality, ImagePositionPatient [x,y,z],
  ImageOrientationPatient [6], PixelSpacing [2], Rows, Columns,
  SliceThickness (optional), PatientAge (optional, DICOM AS such as "045Y").

gate(headers, expected_count) returns {"ok": bool, "reasons": [...],
"summary": {...}}. Reasons and summary never contain UIDs. Checks only
completeness and geometric regularity. It makes no anatomical or medical
judgement, and organ coverage remains a visual check.
"""
import math
import re
import statistics

POS_TOL_MM = 0.01       # positions closer than this count as duplicates
SPACING_REL_TOL = 0.01  # step may differ from the median step by 1 %
SPACING_ABS_TOL = 0.05  # or by 0.05 mm, whichever is larger
GAP_FACTOR = 1.5        # a step this many times the median is a gap
ORIENT_TOL = 1e-4
INPLANE_TOL_MM = 0.5    # slices must share in-plane origin within this
ADULT_YEARS = 18


def _vec(value, n, name):
    if not isinstance(value, (list, tuple)) or len(value) != n:
        raise ValueError(f"{name} must have {n} numbers")
    out = []
    for v in value:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"{name} must have finite numbers")
        out.append(float(v))
    return out


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def age_years(value):
    """DICOM AS to whole years, or None when absent or malformed."""
    m = re.fullmatch(r"(\d{3})([DWMY])", str(value or "").strip())
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return n if unit == "Y" else n // {"M": 12, "W": 52, "D": 365}[unit]


def gate(headers, expected_count):
    reasons = []
    if not isinstance(headers, list) or not headers:
        return dict(ok=False, reasons=["no instances"], summary={})
    try:
        orient = [_vec(h.get("ImageOrientationPatient"), 6, "orientation") for h in headers]
        pos = [_vec(h.get("ImagePositionPatient"), 3, "position") for h in headers]
        px = [_vec(h.get("PixelSpacing"), 2, "pixel spacing") for h in headers]
    except (ValueError, AttributeError) as e:
        return dict(ok=False, reasons=[f"unreadable header: {e}"], summary={})

    if len(headers) != expected_count:
        reasons.append(f"instance count {len(headers)} differs from expected {expected_count}")
    if len({h.get("SeriesInstanceUID") for h in headers}) != 1:
        reasons.append("instances from more than one series")
    if len({h.get("SOPInstanceUID") for h in headers}) != len(headers):
        reasons.append("duplicate instance UIDs")
    if {h.get("Modality") for h in headers} != {"CT"}:
        reasons.append("modality is not CT throughout")
    if len({(h.get("Rows"), h.get("Columns")) for h in headers}) != 1:
        reasons.append("matrix size varies")
    if any(abs(a - b) > 1e-6 for p in px for a, b in zip(p, px[0])):
        reasons.append("pixel spacing varies")

    row, col = orient[0][:3], orient[0][3:]
    if (abs(_dot(row, row) - 1) > 1e-3 or abs(_dot(col, col) - 1) > 1e-3
            or abs(_dot(row, col)) > 1e-3):
        reasons.append("orientation is not orthonormal")
        return dict(ok=False, reasons=reasons, summary={})
    if any(abs(a - b) > ORIENT_TOL for o in orient for a, b in zip(o, orient[0])):
        reasons.append("orientation varies between slices")

    normal = _cross(row, col)
    z = sorted(_dot(p, normal) for p in pos)
    inplane = [(_dot(p, row), _dot(p, col)) for p in pos]
    if any(abs(a - inplane[0][0]) > INPLANE_TOL_MM or abs(b - inplane[0][1]) > INPLANE_TOL_MM
           for a, b in inplane):
        reasons.append("slice origins shift within the plane")

    steps = [b - a for a, b in zip(z, z[1:])]
    summary = dict(instances=len(headers), rows=headers[0].get("Rows"),
                   columns=headers[0].get("Columns"), pixel_spacing_mm=px[0])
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
    elif len(headers) > 1:
        reasons.append("no distinct slice positions")

    thickness = {h.get("SliceThickness") for h in headers}
    if len(thickness) == 1:
        summary["slice_thickness_mm"] = next(iter(thickness))

    ages = {age_years(h.get("PatientAge")) for h in headers}
    if len(ages) != 1 or None in ages:
        reasons.append("age unknown or inconsistent")
    elif next(iter(ages)) < ADULT_YEARS:
        reasons.append("not an adult record")
    return dict(ok=not reasons, reasons=reasons, summary=summary)
