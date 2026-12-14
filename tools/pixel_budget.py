"""Lower-bound memory preflight for a synthetic slice stack, checked before any decoding.

This module is part of an offline, recreational 3D art tool. It only inspects
synthetic header metadata. It never reads files, never decodes pixels, and never
allocates memory in proportion to the image dimensions.

Synthetic example:
    >>> h = {"Rows": 4, "Columns": 4, "BitsAllocated": 16, "BitsStored": 12,
    ...      "HighBit": 11, "SamplesPerPixel": 1, "PixelRepresentation": 0,
    ...      "PhotometricInterpretation": "MONOCHROME2", "RescaleSlope": 1.0,
    ...      "RescaleIntercept": 0.0, "TransferSyntaxUID": "1.2.3.synthetic"}
    >>> pixel_budget([h, dict(h)], {"1.2.3.synthetic"}, 10_000)
    {'ok': True, 'reason': 'ok', 'required_bytes': 320}

Estimate per voxel: 2 bytes of source data, 4 bytes of scaled data, and three
1-byte masks (9 bytes in total). One raw slice of scratch space adds rows*cols*2.

Limitations: the result is only a lower bound. It ignores interpreter overhead,
compressed input buffers, fragmentation, and any copies made later. Reason codes
are fixed strings and never echo input values. It is not a clinical tool and
must not be used with real patient data.
"""

import math

MAX_DIM = 8192
MIN_SLICES = 2
MAX_SLICES = 4096
BYTES_PER_VOXEL = 2 + 4 + 3
SCRATCH_BYTES_PER_PIXEL = 2


def _strict_int(value):
    return type(value) is int


def _finite_number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def _valid_header(h, syntaxes):
    if not isinstance(h, dict):
        return False
    rows, cols = h.get("Rows"), h.get("Columns")
    if not (_strict_int(rows) and _strict_int(cols)):
        return False
    if not (1 <= rows <= MAX_DIM and 1 <= cols <= MAX_DIM):
        return False
    stored, high = h.get("BitsStored"), h.get("HighBit")
    if not (_strict_int(h.get("BitsAllocated")) and h["BitsAllocated"] == 16):
        return False
    if not (_strict_int(stored) and 1 <= stored <= 16):
        return False
    if not (_strict_int(high) and high == stored - 1):
        return False
    if not (_strict_int(h.get("SamplesPerPixel")) and h["SamplesPerPixel"] == 1):
        return False
    rep = h.get("PixelRepresentation")
    if not (_strict_int(rep) and rep in (0, 1)):
        return False
    if h.get("PhotometricInterpretation") != "MONOCHROME2":
        return False
    if type(h.get("PhotometricInterpretation")) is not str:
        return False
    slope, intercept = h.get("RescaleSlope"), h.get("RescaleIntercept")
    if not (_finite_number(slope) and slope > 0 and _finite_number(intercept)):
        return False
    uid = h.get("TransferSyntaxUID")
    if type(uid) is not str or uid not in syntaxes:
        return False
    if "NumberOfFrames" in h:
        frames = h["NumberOfFrames"]
        if not (_strict_int(frames) and frames == 1):
            return False
    return True


def _result(ok, reason, required=0):
    return {"ok": ok, "reason": reason, "required_bytes": required}


def pixel_budget(headers, allowed_syntaxes, budget_bytes):
    """Return {'ok', 'reason', 'required_bytes'} for a synthetic header stack.

    required_bytes is 0 whenever the inputs are invalid. Otherwise it is the
    lower-bound byte estimate, which is compared against budget_bytes.
    """
    if not (_strict_int(budget_bytes) and budget_bytes > 0):
        return _result(False, "invalid_budget")
    if isinstance(allowed_syntaxes, (str, bytes, dict)):
        return _result(False, "invalid_syntax_list")
    try:
        syntaxes = frozenset(allowed_syntaxes)
    except TypeError:
        return _result(False, "invalid_syntax_list")
    if not syntaxes or any(type(s) is not str or not s.strip() for s in syntaxes):
        return _result(False, "invalid_syntax_list")
    if not isinstance(headers, (list, tuple)):
        return _result(False, "invalid_headers")
    count = len(headers)
    if not MIN_SLICES <= count <= MAX_SLICES:
        return _result(False, "invalid_slice_count")

    first = None
    for h in headers:
        if not _valid_header(h, syntaxes):
            return _result(False, "invalid_header")
        # Require uniform stored precision even when per-slice rescaling differs.
        key = (h["Rows"], h["Columns"], h["TransferSyntaxUID"],
               h["PixelRepresentation"], h["BitsStored"])
        if first is None:
            first = key
        elif key != first:
            return _result(False, "non_uniform")

    rows, cols = first[0], first[1]
    pixels = rows * cols
    required = pixels * count * BYTES_PER_VOXEL + pixels * SCRATCH_BYTES_PER_PIXEL
    if required > budget_bytes:
        return _result(False, "over_budget", required)
    return _result(True, "ok", required)