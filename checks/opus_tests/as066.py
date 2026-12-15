import unittest, random, copy, json, hashlib

SLOTS = ('A', 'B', 'C')

def pool_of(order, slot):
    return order['pools']['AB' if slot in ('A', 'B') else 'C']

def first_eligible(rows, ser, sub):
    for r in rows:
        if r['series'] not in ser and r['subject'] not in sub:
            return r
    return None

def replay(order, history):
    # Independent oracle state: (next slot index, tried series, tried subjects, rejections) or None.
    idx, ser, sub, rej = 0, set(), set(), 0
    for e in history:
        if idx >= 3 or rej >= 2 or e.get('slot') != SLOTS[idx]:
            return None
        if e.get('outcome') not in ('accepted', 'rejected'):
            return None
        r = first_eligible(pool_of(order, e['slot']), ser, sub)
        if r is None or type(e.get('rank')) is not int or e['rank'] != r['rank']:
            return None
        ser.add(r['series']); sub.add(r['subject'])
        if e['outcome'] == 'accepted':
            idx += 1
        else:
            rej += 1
    return idx, ser, sub, rej

def expect(order, slot, history):
    st = replay(order, history)
    if st is None or slot not in SLOTS:
        return (False, None)
    idx, ser, sub, rej = st
    if rej >= 2 or idx >= 3 or slot != SLOTS[idx]:
        return (False, None)
    r = first_eligible(pool_of(order, slot), ser, sub)
    return (False, None) if r is None else (True, r['rank'])

def histories(order):
    # Enumerates every valid history reachable from empty (<=19 per catalog).
    out, stack = [], [[]]
    while stack:
        h = stack.pop(); out.append(h)
        idx, ser, sub, rej = replay(order, h)
        if rej >= 2 or idx >= 3:
            continue
        r = first_eligible(pool_of(order, SLOTS[idx]), ser, sub)
        if r is not None:
            for oc in ('accepted', 'rejected'):
                stack.append(h + [{'slot': SLOTS[idx], 'rank': r['rank'], 'outcome': oc}])
    return sorted(out, key=len)

def row(rank, series, subj, b=3, i=2):
    return {'rank': rank, 'series': series, 'subject': subj, 'bytes': b, 'images': i}

def gen_order(rng, sp='S', pp='p'):
    k, pools = 0, {}
    for name, n in (('AB', rng.randint(2, 4)), ('C', rng.randint(1, 3))):
        pools[name] = []
        for i in range(n):
            # Small subject alphabet forces shared subjects within and across pools.
            pools[name].append(row(i + 1, '%s%d' % (sp, k), '%s%d' % (pp, rng.randrange(4)),
                                   rng.randint(1, 9), rng.randint(1, 5)))
            k += 1
    return {'pools': pools}

def trace(h):
    return ','.join('%s%s%s' % (e.get('slot'), e.get('rank'), str(e.get('outcome'))[:1]) for e in h)

def tokens(order):
    return {r[f] for p in order['pools'].values() for r in p for f in ('series', 'subject') if r.get(f)}

H = lambda *s: [{'slot': x[0], 'rank': int(x[1]), 'outcome': 'accepted' if x[2] == 'a' else 'rejected'} for x in s]

CAT = {'pools': {'AB': [row(1, 'S0', 'p0'), row(2, 'S1', 'p0'), row(3, 'S2', 'p1'), row(4, 'S3', 'p2')],
                 'C': [row(1, 'S4', 'p1'), row(2, 'S5', 'p3')]}}

class Base(unittest.TestCase):
    def run_choose(self, order, slot, history, tag):
        res = subject.choose(copy.deepcopy(order), slot, copy.deepcopy(history))
        self.assertIsInstance(res, dict, tag)
        self.assertIsInstance(res.get('ok'), bool, tag)
        self.assertIsInstance(res.get('reason'), str, tag)
        if res['ok']:
            self.assertIs(type(res.get('rank')), int, tag)
        else:  # Assumes refusals carry rank None (contract: int or None).
            self.assertIsNone(res.get('rank'), tag)
        blob = json.dumps(res, sort_keys=True, default=str)
        for t in tokens(order) if isinstance(order, dict) and 'pools' in order and 'C' in order['pools'] else ():
            self.assertNotIn(t, blob, tag + ' token leak')
        return res

    def pair(self, order, slot, history, tag):
        res = self.run_choose(order, slot, history, tag)
        return (res['ok'], res['rank'])

class TestOracleEquivalence(Base):
    def test_enumerated_states_match_oracle(self):
        rng, fails = random.Random(6601), []
        for ci in range(8):
            order = gen_order(rng)
            for h in histories(order):
                for s in SLOTS:
                    got, exp = self.pair(order, s, h, 'c%d' % ci), expect(order, s, h)
                    if got != exp:
                        fails.append((len(h), ci, trace(h), s, exp, got))
        if fails:
            f = min(fails, key=lambda f: (f[0], f[1]))  # minimal failing trace, no identifiers
            self.fail('c%d h=[%s] q=%s exp=%s got=%s (%d fails)' % (f[1], f[2], f[3], f[4], f[5], len(fails)))

    def test_one_change_trace_mutations(self):
        rng = random.Random(6602)
        for ci in range(6):
            order = gen_order(rng)
            for hi, h in enumerate(histories(order)):
                if not h:
                    continue
                st = replay(order, h)
                q = SLOTS[st[0]] if st[0] < 3 else 'C'
                last = h[-1]
                muts = {'rank+1': dict(last, rank=last['rank'] + 1),
                        'slot': dict(last, slot=SLOTS[(SLOTS.index(last['slot']) + 1) % 3]),
                        'outcome': dict(last, outcome='maybe')}
                for mk, m in muts.items():
                    tag = 'c%d h%d %s' % (ci, hi, mk)
                    got = self.pair(order, q, h[:-1] + [m], tag)
                    self.assertEqual(got, expect(order, q, h[:-1] + [m]), tag)
                    self.assertFalse(got[0], tag)

class TestInvariants(Base):
    def test_bijective_token_renaming(self):
        rng = random.Random(6603)
        for ci in range(6):
            order = gen_order(rng)
            ren = {t: 'x' + hashlib.sha256(t.encode()).hexdigest()[:10] for t in tokens(order)}
            self.assertEqual(len(set(ren.values())), len(ren))
            alt = copy.deepcopy(order)
            for p in alt['pools'].values():
                for r in p:
                    r['series'], r['subject'] = ren[r['series']], ren[r['subject']]
            for hi, h in enumerate(histories(order)):
                st = replay(order, h)
                q = SLOTS[st[0]] if st[0] < 3 else 'C'
                tag = 'c%d h%d' % (ci, hi)
                self.assertEqual(self.run_choose(order, q, h, tag), self.run_choose(alt, q, h, tag + ' ren'), tag)

    def test_reserve_isolation(self):
        # Replacing the C pool must not affect A/B decisions whose history never touched C.
        rng = random.Random(6604)
        for ci in range(5):
            order = gen_order(rng)
            alt = copy.deepcopy(order)
            alt['pools']['C'] = gen_order(rng, 'R', 'q')['pools']['C']
            for hi, h in enumerate(histories(order)):
                if any(e['slot'] == 'C' for e in h):
                    continue
                for s in ('A', 'B'):
                    tag = 'c%d h%d q%s' % (ci, hi, s)
                    self.assertEqual(self.pair(order, s, h, tag), self.pair(alt, s, h, tag + ' alt'), tag)

class TestScenarios(Base):
    def test_passing_control(self):
        self.assertEqual(self.pair(CAT, 'A', [], 'ctl'), (True, 1))
        extra = copy.deepcopy(CAT); extra['pools']['AB'][0]['note'] = 'x'
        self.assertEqual(self.pair(extra, 'A', [], 'ctl-extra'), (True, 1))

    def test_subject_exclusion_and_stop(self):
        cases = [(H('A1r'), 'A', (True, 3)), (H('A1r', 'A3a'), 'B', (True, 4)),
                 (H('A1r', 'A3a', 'B4a'), 'C', (True, 2)), (H('A1a'), 'B', (True, 3)),
                 (H('A1a', 'B3r'), 'B', (True, 4)), (H('A1a', 'B3r', 'B4r'), 'B', (False, None)),
                 (H('A1a', 'B3r', 'B4r'), 'C', (False, None)), (H('A1r', 'A2a'), 'B', (False, None)),
                 (H('A1a', 'A3a'), 'B', (False, None)), (H('A1a', 'B3a', 'C1a'), 'C', (False, None)),
                 (H('A1a', 'B3a', 'C2a'), 'C', (False, None)), (H(), 'B', (False, None))]
        for i, (h, q, exp) in enumerate(cases):
            self.assertEqual(expect(CAT, q, h), exp, 'oracle s%d' % i)
            self.assertEqual(self.pair(CAT, q, h, 's%d' % i), exp, 's%d' % i)

    def test_exhausted_pool(self):
        ex = {'pools': {'AB': [row(1, 'S0', 'p0'), row(2, 'S1', 'p0')], 'C': [row(1, 'S2', 'p1')]}}
        self.assertEqual(self.pair(ex, 'B', H('A1a'), 'ex'), (False, None))

    def test_malformed_one_change(self):
        def m(f):
            o = copy.deepcopy(CAT); f(o['pools']); return o
        bad = [lambda p: p['AB'][0].update(bytes=0), lambda p: p['AB'][1].update(images=-1),
               lambda p: p['AB'][0].update(subject='  '), lambda p: p['AB'][2].update(series=''),
               lambda p: p['AB'][1].update(rank=3), lambda p: p['C'][0].update(series='S0'),
               lambda p: p.pop('C'), lambda p: p['AB'][0].pop('subject'),
               lambda p: p['AB'][0].update(bytes='5')]
        for i, f in enumerate(bad):  # Assumes whole-order validation, even of the unused pool.
            self.assertFalse(self.run_choose(m(f), 'A', [], 'm%d' % i)['ok'], 'm%d' % i)
        for i, h in enumerate([[{'slot': 'A', 'rank': 1, 'outcome': 'maybe'}],
                               [{'slot': 'D', 'rank': 1, 'outcome': 'accepted'}],
                               [{'slot': 'A', 'rank': '1', 'outcome': 'accepted'}]]):
            self.assertFalse(self.run_choose(CAT, 'B', h, 'mh%d' % i)['ok'], 'mh%d' % i)
        self.assertFalse(self.run_choose(CAT, 'D', [], 'mq')['ok'], 'mq')
