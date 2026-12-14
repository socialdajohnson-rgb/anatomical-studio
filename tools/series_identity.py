"""Synthetic identity check of a scan header list against its manifest plan.

Part of the offline readiness checks for a recreational 3D art tool. This
module only inspects plain in-memory dictionaries. It does not read files,
use the network, or handle real patient data, and it gives no clinical advice.

Synthetic example:
    >>> plan = {"SeriesInstanceUID": "1.2.3", "StudyInstanceUID": "1.2",
    ...         "count": 2}
    >>> base = {"SeriesInstanceUID": "1.2.3", "StudyInstanceUID": "1.2",
    ...         "FrameOfReferenceUID": "1.9", "Modality": "CT"}
    >>> headers = [dict(base, SOPInstanceUID="1.2.3.1"),
    ...            dict(base, SOPInstanceUID="1.2.3.2")]
    >>> verify_identity(plan, headers)
    {'ok': True, 'reasons': [], 'count': 2}

Limitations:
    - Accepts plain dict and list/tuple inputs only. Other mapping or
      sequence types are rejected as malformed.
    - ImageType must be a list or tuple of ASCII strings. Compare scout and
      localizer labels after trimming and folding case. Reject joined strings.
    - Plan eligibility is not assumed. The plan itself is validated.
    - Results contain fixed reason codes only. No input values are echoed.
"""

import re

_UID_RE = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))*")
_UID_FIELDS = ("SeriesInstanceUID", "StudyInstanceUID",
               "SOPInstanceUID", "FrameOfReferenceUID")
_HEADER_REQUIRED = _UID_FIELDS + ("Modality",)
_REJECT_IMAGE_TYPES = frozenset({"LOCALIZER", "SCOUT"})


def _uid_ok(value):
    """Return True when value is a well-formed synthetic UID string."""
    return (type(value) is str and 1 <= len(value) <= 64
            and _UID_RE.fullmatch(value) is not None)


def _is_int(value):
    """Strict int check that excludes bool."""
    return type(value) is int


def _check_plan(plan, reasons):
    """Validate the plan and return (series, study, count) or Nones."""
    if not isinstance(plan, dict):
        reasons.add("plan_invalid")
        return None, None, None
    uids = []
    for key in ("SeriesInstanceUID", "StudyInstanceUID"):
        if key not in plan:
            reasons.add("plan_missing_field")
            uids.append(None)
        elif type(plan[key]) is not str:
            reasons.add("plan_malformed_type")
            uids.append(None)
        elif not _uid_ok(plan[key]):
            reasons.add("plan_malformed_uid")
            uids.append(None)
        else:
            uids.append(plan[key])
    count = plan.get("count") if "count" in plan else None
    if "count" not in plan:
        reasons.add("plan_missing_field")
        count = None
    elif not _is_int(count) or count <= 0:
        reasons.add("plan_count_invalid")
        count = None
    return uids[0], uids[1], count


def _check_header(hdr, series, study, reasons, sops, frames, studies):
    """Validate a single header dict, updating shared state."""
    if not isinstance(hdr, dict):
        reasons.add("header_invalid")
        return
    for key in _HEADER_REQUIRED:
        if key not in hdr:
            reasons.add("missing_field")
            continue
        if type(hdr[key]) is not str:
            reasons.add("malformed_type")
            continue
        if key in _UID_FIELDS and not _uid_ok(hdr[key]):
            reasons.add("malformed_uid")
            continue
        value = hdr[key]
        if key == "SeriesInstanceUID" and series is not None \
                and value != series:
            reasons.add("series_mismatch")
        elif key == "StudyInstanceUID":
            studies.add(value)
            if study is not None and value != study:
                reasons.add("study_mismatch")
        elif key == "SOPInstanceUID":
            if value in sops:
                reasons.add("duplicate_sop")
            sops.add(value)
        elif key == "FrameOfReferenceUID":
            frames.add(value)
        elif key == "Modality" and value != "CT":
            reasons.add("modality_not_ct")
    if "NumberOfFrames" in hdr:
        nof = hdr["NumberOfFrames"]
        if not _is_int(nof):
            reasons.add("malformed_type")
        elif nof != 1:
            reasons.add("multiframe_invalid")
    if "ImageType" in hdr:
        itype = hdr["ImageType"]
        if not isinstance(itype, (list, tuple)):
            reasons.add("malformed_type")
            return
        for item in itype:
            if type(item) is not str or not item.isascii():
                reasons.add("malformed_type")
            elif item.strip().upper() in _REJECT_IMAGE_TYPES:
                reasons.add("localizer_present")


def verify_identity(plan, headers):
    """Check synthetic headers against a synthetic plan.

    Returns {'ok': bool, 'reasons': sorted unique codes, 'count': int},
    where count is the number of supplied headers (0 if not a list/tuple).
    """
    reasons = set()
    series, study, count = _check_plan(plan, reasons)
    if not isinstance(headers, (list, tuple)):
        reasons.add("headers_invalid")
        return {"ok": False, "reasons": sorted(reasons), "count": 0}
    n = len(headers)
    if n < 2:
        reasons.add("too_few_headers")
    if count is not None and count != n:
        reasons.add("count_mismatch")
    sops, frames, studies = set(), set(), set()
    for hdr in headers:
        _check_header(hdr, series, study, reasons, sops, frames, studies)
    if len(frames) > 1:
        reasons.add("mixed_frames")
    if len(studies) > 1:
        reasons.add("multiple_studies")
    return {"ok": not reasons, "reasons": sorted(reasons), "count": n}
