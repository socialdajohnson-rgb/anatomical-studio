"""AS-065 generative regression suite for contract AS-026 validate_meter.

Assumptions where the contract is silent: the digest key is 'sha256', the reason
key is 'reason', and every status except 'started' is finished and needs 'ended'.
Spent bytes = sum of 'received' over all attempts, as the example and cap rule imply.
"""
import copy
import itertools
import random
import unittest

LIM = {'AB': 200, 'C': 300}
SHA = '0123456789abcdef' * 4
MARK = 'zq9mark'
BIG = 10 ** 9
STATUSES = ('started', 'interrupted', 'failed', 'received', 'rejected')
INF, NAN = float('inf'), float('nan')


def rsv(e):
    return e + e // 20


def att(status, series='s0', e=100, rec=None, rank=1, pool='AB', t=1.0):
    a = dict(pool=pool, rank=rank, series=series, expected=e,
             received=rsv(e) if rec is None else rec, started=t, status=status)
    if status != 'started':
        a['ended'] = t + 0.5
    if status in ('received', 'rejected'):
        a['sha256'] = SHA
    if status == 'rejected':
        a['reason'] = 'synthetic'
    return a


def base():
    return [att('failed', MARK, rec=250, rank=1), att('received', MARK, rank=2, t=2.0),
            att('started', MARK + 'b', 7, None, 3, 'C', 3.0)]


def call(atts, cap=BIG, state_cap=None, limits=None):
    state = {'cap': cap if state_cap is None else state_cap, 'attempts': atts}
    return subject.validate_meter(state, cap, copy.deepcopy(LIM) if limits is None else limits)


def stream(rng):
    atts, rank = [], 0
    for s in range(rng.randint(1, 4)):
        kinds = [rng.choice(('failed', 'interrupted')) for _ in range(rng.randint(0, 2))]
        kinds.append(rng.choice(('received', 'rejected', None)))
        for k in kinds:
            if k is None:
                continue
            pool = rng.choice(('AB', 'C'))
            e = rng.randint(1, LIM[pool])
            rec = {'failed': rng.randint(0, 3 * e), 'interrupted': rsv(e)}.get(k, rng.randint(e, rsv(e)))
            rank += 1
            atts.append(att(k, 's%d' % s, e, rec, rank, pool, float(rank)))
    if not atts or rng.random() < 0.5:
        rank += 1
        atts.append(att('started', 'tail', 7, None, rank, 'C', float(rank)))
    return atts


class ExplicitSpec(unittest.TestCase):
    def raises(self, fn, idx):
        try:
            fn()
        except ValueError as ex:
            self.assertNotIn(MARK, str(ex), 'raw value leaked %s' % idx)
            return
        except Exception as ex:
            self.fail('%s raised %s, not ValueError' % (idx, type(ex).__name__))
        self.fail('%s accepted' % idx)

    def bad(self, atts, idx, **kw):
        self.raises(lambda: call(atts, **kw), idx)

    def ok(self, atts, idx, cap=BIG):
        try:
            got = call(atts, cap)
        except Exception as ex:
            self.fail('valid %s raised %s' % (idx, type(ex).__name__))
        self.assertIs(type(got), int, idx)
        self.assertEqual(got, sum(a['received'] for a in atts), idx)

    def test_control_example(self):
        st = {'cap': 500, 'attempts': [dict(pool='AB', rank=1, series='demo', expected=100,
                                            received=105, started=0.0, status='started')]}
        self.assertEqual(subject.validate_meter(st, 500, {'AB': 200, 'C': 300}), 105)

    def test_control_generated_streams_and_cap_boundary(self):
        rng = random.Random(26065)
        for i in range(60):
            atts = stream(rng)
            total = sum(a['received'] for a in atts)
            self.ok(atts, 'gen%d' % i, cap=max(total, 1) + rng.randint(0, 2))
            if total:
                self.bad(atts, 'gen%d-over' % i, cap=total - 1)

    def test_failed_counts_actual_bytes_incl_oversized(self):
        cases = [(e, r) for e in (1, 19, 20, 100, 200) for r in (0, e - 1, rsv(e) + 1, 3 * e)]
        for i, (e, r) in enumerate(cases):
            self.ok([att('failed', e=e, rec=r)], 'fail%d' % i)

    def test_finished_needs_finite_ordered_ended(self):
        ends = tuple(enumerate((None, 0.5, INF, NAN, True, 'x')))
        for st, (i, end) in itertools.product(('failed', 'received', 'rejected'), ends):
            a = att(st, rec=250 if st == 'failed' else None)
            if end is None:
                del a['ended']
            else:
                a['ended'] = end
            self.bad([a], 'end-%s-%d' % (st, i))

    def test_reserved_exact_for_started_and_interrupted(self):
        for st, e, d in itertools.product(('started', 'interrupted'), (1, 19, 20, 41, 200), (-2, -1, 1, 2)):
            self.bad([att(st, e=e, rec=rsv(e) + d)], 'rsv-%s-%d%+d' % (st, e, d))
        for e in (1, 20, 200):
            self.ok([att('interrupted', e=e)], 'rsv-int-%d' % e)

    def test_success_window(self):
        for st, e in itertools.product(('received', 'rejected'), (1, 19, 20, 41, 200)):
            for r in range(e, rsv(e) + 1):
                self.ok([att(st, e=e, rec=r)], 'win-%s-%d-%d' % (st, e, r))
            for r in (e - 1, rsv(e) + 1):
                self.bad([att(st, e=e, rec=r)], 'win-%s-%d-%d' % (st, e, r))

    def test_sha_shape(self):
        shas = (SHA.upper(), SHA[:-1], SHA + '0', 'g' + SHA[1:], None, 7, b'x' * 64)
        for st, (i, sha) in itertools.product(('received', 'rejected'), tuple(enumerate(shas))):
            a = att(st)
            if sha is None:
                del a['sha256']
            else:
                a['sha256'] = sha
            self.bad([a], 'sha-%s-%d' % (st, i))

    def test_rejected_keeps_sha_and_gains_reason(self):
        rej = dict(att('received', rec=103), status='rejected', reason='mismatch')
        self.ok([rej], 'rej-ok')
        for i, rsn in enumerate((None, 3, True, b'r', ['r'])):
            a = dict(rej)
            if rsn is None:
                del a['reason']
            else:
                a['reason'] = rsn
            self.bad([a], 'rej-reason%d' % i)
        a = dict(rej)
        del a['sha256']
        self.bad([a], 'rej-nosha')

    def test_series_locked_after_received_or_rejected(self):
        for i, (p, later) in enumerate(itertools.product(('received', 'rejected'), STATUSES)):
            self.bad([att(p, rank=1), att(later, rank=2, t=2.0)], 'lock%d' % i)
        for i, p in enumerate(('failed', 'interrupted')):
            self.ok([att(p, rank=1), att('received', rank=2, t=2.0)], 'retry%d' % i)

    def test_started_only_final(self):
        for i, later in enumerate(STATUSES):
            self.bad([att('started', 'a', rank=1), att(later, 'b', rank=2, t=2.0)], 'tail%d' % i)

    def test_cap_pool_and_limits(self):
        self.bad([att('received')], 'cap-mismatch', state_cap=BIG + 1)
        self.bad([att('received', e=1)], 'cap-bool', cap=True)
        self.bad([att('received', e=1)], 'statecap-bool', cap=1, state_cap=True)
        for i, p in enumerate(('A', 'B', 'ab', '', None, ['AB'])):
            self.bad([att('received', pool=p)], 'pool%d' % i)
        self.ok([att('received', e=200), att('received', 's1', 300, None, 2, 'C', 2.0)], 'at-lim')
        self.bad([att('received', e=201)], 'over-lim-ab')
        self.bad([att('received', e=301, pool='C')], 'over-lim-c')
        lims = ({'AB': 200}, {'AB': 200, 'C': 300, 'D': 1}, {'AB': True, 'C': 300}, {'AB': 0, 'C': 300},
                {'AB': 200.0, 'C': 300}, [('AB', 200), ('C', 300)], None)
        for i, lim in enumerate(lims):
            self.bad([att('started', pool='C', e=7)], 'lim%d' % i, limits=lim)

    def test_malformed_state(self):
        good = att('started', e=7, pool='C')
        states = (None, [], {'cap': BIG}, {'attempts': [good]}, {'cap': BIG, 'attempts': None},
                  {'cap': BIG, 'attempts': [None]}, {'cap': BIG, 'attempts': [[]]},
                  {'cap': float(BIG), 'attempts': [good]})
        for i, st in enumerate(states):
            self.raises(lambda: subject.validate_meter(st, BIG, copy.deepcopy(LIM)), 'state%d' % i)

    def test_field_mutations_and_deletions(self):
        bad_vals = {'rank': (True, 0, -1, 1.5, '1', None), 'expected': (True, 0, -1, 100.0, None, 201),
                    'received': (True, -1, 1.5, None), 'series': ('', 3, None, b's'),
                    'status': ('done', 'Received', None, True), 'pool': ('A', 'B', None),
                    'started': (True, -1.0, NAN, INF, None, 'x')}
        for k, (field, vals) in itertools.product(range(3), bad_vals.items()):
            for j, v in enumerate(vals):
                atts = base()
                atts[k][field] = v
                self.bad(atts, 'mut%d-%s-%d' % (k, field, j))
        for k in range(3):
            for field in list(base()[k]):
                atts = base()
                del atts[k][field]
                self.bad(atts, 'del%d-%s' % (k, field))

    def test_huge_values_only_valueerror_never_clamped(self):
        fields = ('started', 'ended', 'rank', 'received', 'expected')
        for i, (k, f, v) in enumerate(itertools.product(range(3), fields, (10 ** 400, -10 ** 400, 2 ** 63, 1e308))):
            atts = base()
            atts[k][f] = v  # huge-but-finite validity is unspecified; only crash type is checked
            try:
                got = call(atts)
            except ValueError as ex:
                self.assertNotIn(MARK, str(ex), 'leak huge%d' % i)
                continue
            except Exception as ex:
                self.fail('huge%d raised %s' % (i, type(ex).__name__))
            self.assertIs(type(got), int, 'huge%d' % i)
            self.assertLessEqual(got, BIG, 'huge%d' % i)


class RecommendedCompatibility(unittest.TestCase):
    """Real meter shapes outside the explicit spec, so marked expectedFailure."""

    @unittest.expectedFailure
    def test_failed_record_with_exception_type_reason(self):
        # The spec neither permits nor forbids a 'reason' key on failed attempts.
        a = att('failed', rec=250)
        a['reason'] = 'TimeoutError'
        self.assertEqual(call([a]), 250, 'compat-fail-reason')

    @unittest.expectedFailure
    def test_interrupted_receipt_left_started_with_ended(self):
        # The spec does not say whether an unfinished 'started' record may carry 'ended'.
        a = att('started', e=100)
        a['ended'] = 2.0
        self.assertEqual(call([a]), 105, 'compat-started-ended')