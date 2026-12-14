"""Candidate selection for a fixed public case queue (AS-016, synthetic contract).

choose(order, slot, history) replays history and returns the rank of the next
eligible row for the requested slot, or a refusal with a fixed reason code.

Rules:
- Slots are filled in order A, then B, then C. A and B draw from pool 'AB',
  C draws from pool 'C'.
- The eligible row is the first row, in rank order, whose series has not been
  attempted and whose subject has not been tried in any slot.
- Every history entry must name the current slot and the eligible rank.
  Anything else is refused as out of order or as a fabricated skip.
- An accepted entry fills its slot. A second rejection ends the queue.

Synthetic example:
    >>> row = lambda r, s, p: {'rank': r, 'series': s, 'subject': p,
    ...                        'bytes': 10, 'images': 1}
    >>> order = {'pools': {'AB': [row(1, 's1', 'p1'), row(2, 's2', 'p2')],
    ...                    'C': [row(1, 's3', 'p1'), row(2, 's4', 'p3')]}}
    >>> choose(order, 'A', [])
    {'ok': True, 'rank': 1, 'reason': 'selected'}
    >>> h = [{'slot': 'A', 'rank': 1, 'outcome': 'accepted'},
    ...      {'slot': 'B', 'rank': 2, 'outcome': 'accepted'}]
    >>> choose(order, 'C', h)
    {'ok': True, 'rank': 2, 'reason': 'selected'}

Limitations: this works only on the synthetic contract above. Tokens are
compared exactly after stripping surrounding whitespace. Extra row and entry
fields are ignored. Pools other than 'AB' and 'C' are ignored. The function
does no IO and gives no clinical meaning to any field. The output never
contains series or subject tokens.
"""

SLOTS = ('A', 'B', 'C')
POOL_FOR = {'A': 'AB', 'B': 'AB', 'C': 'C'}
OUTCOMES = ('accepted', 'rejected')
REASONS = frozenset({
    'selected', 'malformed_order', 'malformed_history', 'malformed_slot',
    'out_of_order', 'fabricated_skip', 'duplicate_accept', 'slot_filled',
    'rejection_limit', 'pool_exhausted',
})


def _result(ok, rank, reason):
    """Build the fixed-shape result; rank is only kept on success."""
    assert reason in REASONS
    return {'ok': ok, 'rank': rank if ok else None, 'reason': reason}


def _pos_int(value):
    """True for a positive int that is not a bool."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _token(value):
    """Return the stripped token, or None if it is not a nonblank string."""
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _parse_order(order):
    """Return {pool: [(series, subject), ...]} in rank order, or None."""
    if not isinstance(order, dict) or not isinstance(order.get('pools'), dict):
        return None
    pools, seen_series = {}, set()
    for name in ('AB', 'C'):
        rows = order['pools'].get(name)
        if not isinstance(rows, list):
            return None
        parsed = []
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict) or not _pos_int(row.get('rank')):
                return None
            if row['rank'] != index:
                return None
            if not (_pos_int(row.get('bytes')) and _pos_int(row.get('images'))):
                return None
            series, subject = _token(row.get('series')), _token(row.get('subject'))
            if series is None or subject is None or series in seen_series:
                return None
            seen_series.add(series)
            parsed.append((series, subject))
        pools[name] = parsed
    return pools


def _valid_entry(entry):
    """True if a history entry has a known slot, a rank and a known outcome."""
    return (isinstance(entry, dict) and entry.get('slot') in SLOTS
            and _pos_int(entry.get('rank'))
            and entry.get('outcome') in OUTCOMES)


def _first_eligible(rows, used_series, used_subjects):
    """Return the 1-based rank of the first eligible row, or None."""
    for rank, (series, subject) in enumerate(rows, start=1):
        if series not in used_series and subject not in used_subjects:
            return rank
    return None


def choose(order, slot, history):
    """Return {'ok', 'rank', 'reason'} for the next candidate of slot."""
    pools = _parse_order(order)
    if pools is None:
        return _result(False, None, 'malformed_order')
    if not isinstance(slot, str) or slot not in SLOTS:
        return _result(False, None, 'malformed_slot')
    if not isinstance(history, list) or not all(_valid_entry(e) for e in history):
        return _result(False, None, 'malformed_history')

    used_series, used_subjects, accepted = set(), set(), set()
    current, rejections = 0, 0
    for entry in history:
        if rejections >= 2:
            return _result(False, None, 'rejection_limit')
        if entry['slot'] in accepted:
            return _result(False, None, 'duplicate_accept')
        if current >= len(SLOTS) or entry['slot'] != SLOTS[current]:
            return _result(False, None, 'out_of_order')
        rows = pools[POOL_FOR[entry['slot']]]
        expected = _first_eligible(rows, used_series, used_subjects)
        if expected is None:
            return _result(False, None, 'pool_exhausted')
        if entry['rank'] != expected:
            return _result(False, None, 'fabricated_skip')
        series, subject = rows[expected - 1]
        used_series.add(series)
        used_subjects.add(subject)
        if entry['outcome'] == 'accepted':
            accepted.add(entry['slot'])
            current += 1
        else:
            rejections += 1

    if rejections >= 2:
        return _result(False, None, 'rejection_limit')
    if slot in accepted:
        return _result(False, None, 'slot_filled')
    if slot != SLOTS[current]:
        return _result(False, None, 'out_of_order')
    rank = _first_eligible(pools[POOL_FOR[slot]], used_series, used_subjects)
    if rank is None:
        return _result(False, None, 'pool_exhausted')
    return _result(True, rank, 'selected')
