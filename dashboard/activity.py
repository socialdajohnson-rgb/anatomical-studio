"""Pure status derivation for the local development activity dashboard.

States:
  running      dispatch running, worker verified alive, no terminal receipt
  review       receipt reports review, PM has not checked it yet
  done         receipt reports review and PM reviewed this exact result
  blocked      receipt reports blocked
  interrupted  dispatch interrupted-or-blocked, running but not alive,
               or an orphaned started receipt with no dispatch
  invalid      conflicting or missing records, unknown status, bad times
"""
import math

DISPATCH_STATUSES = {"running", "pending-review", "interrupted-or-blocked"}
RECEIPT_STATUSES = {"started", "review", "blocked"}
ELAPSED_KEY = {"opus": "elapsed", "qwen": "elapsed_sec"}
SLACK = 10


def _num(value):
    """Return a finite non-negative float, else None (booleans rejected)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return float(value)


def _result(job, role, state, started=None, ended=None, duration=None, checked=False):
    return {"id": job, "agent": role, "state": state, "started": started,
            "ended": ended, "duration": duration, "checked": checked}


def _state(ds, rs, alive, reviewed):
    if ds == "pending-review" and rs != "review":
        return "invalid"
    if ds == "interrupted-or-blocked" and rs == "review":
        return "invalid"
    if rs == "blocked":
        return "blocked"
    if rs == "review":
        return "done" if reviewed is True else "review"
    if ds == "running":
        return "running" if alive is True else "interrupted"
    if ds == "interrupted-or-blocked" or rs == "started":
        return "interrupted"
    return "invalid"


def worker_event(job, role, dispatch, receipt, reviewed, alive, now):
    dispatch = dispatch if isinstance(dispatch, dict) else None
    receipt = receipt if isinstance(receipt, dict) else None
    now = _num(now)
    if role not in ELAPSED_KEY or dispatch is None or receipt is None or now is None:
        return _result(job, role, "invalid")
    if dispatch and (dispatch.get("task") != job or dispatch.get("role") != role):
        return _result(job, role, "invalid")
    if receipt and receipt.get("task") != job:
        return _result(job, role, "invalid")

    ds = dispatch.get("status") if dispatch else None
    rs = receipt.get("status") if receipt else None
    if (dispatch and ds not in DISPATCH_STATUSES) or (receipt and rs not in RECEIPT_STATUSES):
        return _result(job, role, "invalid")

    state = _state(ds, rs, alive, reviewed)
    if state == "invalid":
        return _result(job, role, state)

    d_start = _num(dispatch.get("start_epoch")) if dispatch else None
    r_start = _num(receipt.get("start")) if receipt else None
    for t in (d_start, r_start):
        if t is not None and t > now + SLACK:
            return _result(job, role, "invalid")
    started = d_start if d_start is not None else r_start

    duration = _num(receipt.get(ELAPSED_KEY[role])) if receipt else None
    recorded = _num(receipt.get("recorded")) if receipt else None
    ended = None
    if state in ("review", "done", "blocked"):
        if recorded is not None:
            ended = recorded
        elif started is not None and duration is not None:
            ended = started + duration
        if started is None and ended is not None and duration is not None:
            started = ended - duration
            if started < 0:
                return _result(job, role, "invalid")

    if started is not None:
        limit_end = ended if ended is not None else now
        if limit_end < started:
            return _result(job, role, "invalid")
        if duration is not None and duration > limit_end - started + SLACK:
            return _result(job, role, "invalid")
    if ended is not None and ended > now + SLACK:
        return _result(job, role, "invalid")

    return _result(job, role, state, started, ended, duration, state == "done")