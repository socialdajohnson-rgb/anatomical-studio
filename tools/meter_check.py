"""Offline transfer state validation (AS-026 with AS-101 receiver compatibility).

validate_meter(state, cap, limits) returns the total spent bytes for a
synthetic transfer meter or raises ValueError with a fixed code. Error
messages never contain raw input values. Values are never clamped.

Rules:
- state is exactly {'cap': int, 'attempts': list of dicts}; state cap == cap.
- limits has exactly the keys "AB" and "C" with positive int values.
  "AB" is one literal pool; "A" and "B" are always invalid pools.
- started and interrupted attempts reserve expected + expected // 20 bytes,
  and their received field must equal that reservation exactly.
- failed attempts count actual received bytes, including an oversized chunk.
- received and rejected attempts need expected <= received <= reservation
  and a lowercase 64-hex sha256; rejected attempts also need a reason.
- Every status except started is finished and needs finite ended >= started.
  A caught interruption can timestamp an unresolved started record, unlike
  a hard exit. A failed stream can have a reason but never a success hash.
- Only the final attempt may be started.
- No attempt may reuse a series already received or rejected earlier.
- The running total must never exceed cap.
"""
import math

_BASE = frozenset({'pool', 'rank', 'series', 'expected', 'received',
                   'started', 'status'})
_STATUSES = frozenset({'started', 'interrupted', 'failed', 'received',
                       'rejected'})
_RESERVED = frozenset({'started', 'interrupted'})
_SUCCESS = frozenset({'received', 'rejected'})
_HEX = frozenset('0123456789abcdef')


def _int(value, minimum):
    return type(value) is int and value >= minimum


def _ts(value):
    if type(value) is int:
        return value >= 0
    if type(value) is float:
        return math.isfinite(value) and value >= 0.0
    return False


def _sha(value):
    return type(value) is str and len(value) == 64 and set(value) <= _HEX


def validate_meter(state, cap, limits, *, tolerance=0.05):
    """Validate a synthetic meter state and return spent bytes.

    Raises ValueError with a fixed code on any malformed or illegal input.
    """
    if (type(tolerance) not in (int, float) or not 0 <= tolerance <= 1):
        raise ValueError('bad_tolerance')
    if not _int(cap, 0):
        raise ValueError('bad_cap')
    if type(limits) is not dict or set(limits) != {'AB', 'C'}:
        raise ValueError('bad_limits')
    if not all(_int(limits[key], 1) for key in ('AB', 'C')):
        raise ValueError('bad_limits')
    if type(state) is not dict or set(state) != {'cap', 'attempts'}:
        raise ValueError('bad_state')
    if not _int(state['cap'], 0):
        raise ValueError('bad_cap')
    if state['cap'] != cap:
        raise ValueError('cap_mismatch')
    attempts = state['attempts']
    if type(attempts) is not list:
        raise ValueError('bad_attempts')

    closed = set()
    spent = 0
    last = len(attempts) - 1
    for index, attempt in enumerate(attempts):
        if type(attempt) is not dict:
            raise ValueError('bad_attempt')
        status = attempt.get('status')
        if type(status) is not str or status not in _STATUSES:
            raise ValueError('bad_status')
        fields = set(_BASE)
        if status != 'started' or 'ended' in attempt:
            fields.add('ended')
        if status in _SUCCESS:
            fields.add('sha256')
        if status == 'rejected' or (status == 'failed' and 'reason' in attempt):
            fields.add('reason')
        if set(attempt) != fields:
            raise ValueError('bad_fields')

        pool = attempt['pool']
        if type(pool) is not str or pool not in ('AB', 'C'):
            raise ValueError('bad_pool')
        if not _int(attempt['rank'], 1):
            raise ValueError('bad_rank')
        series = attempt['series']
        if type(series) is not str or not series.strip():
            raise ValueError('bad_series')
        expected = attempt['expected']
        if not _int(expected, 1) or expected > limits[pool]:
            raise ValueError('bad_expected')
        received = attempt['received']
        if not _int(received, 0):
            raise ValueError('bad_received')
        started = attempt['started']
        if not _ts(started):
            raise ValueError('bad_started')
        if 'ended' in fields:
            ended = attempt['ended']
            if not _ts(ended) or ended < started:
                raise ValueError('bad_ended')
        if status == 'started' and index != last:
            raise ValueError('started_not_final')

        reservation = expected + (expected // 20 if tolerance == 0.05 else int(expected * tolerance))
        if status in _RESERVED and received != reservation:
            raise ValueError('bad_reservation')
        if status in _SUCCESS:
            if not expected <= received <= reservation:
                raise ValueError('bad_received')
            if not _sha(attempt['sha256']):
                raise ValueError('bad_sha256')
        if 'reason' in fields:
            reason = attempt['reason']
            if type(reason) is not str or not reason.strip() or len(reason) > 120:
                raise ValueError('bad_reason')

        if series in closed:
            raise ValueError('series_closed')
        if status in _SUCCESS:
            closed.add(series)

        spent += received
        if spent > cap:
            raise ValueError('over_cap')
    return spent
