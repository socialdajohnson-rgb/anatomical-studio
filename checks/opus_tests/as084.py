"""Integration rehearsal: scan meter (subject26.validate_meter) vs software plan
(subject30.check_install_plan) as separate ledgers.
Assumptions: PM injects globals subject26 and subject30; scan spend is the sum of
received bytes; needed_bytes excludes only present+verified items;
remaining_bytes = budget - prior; fits means prior + needed <= budget.
Unproved: fixed error code values (unspecified), meaning of count, remaining_bytes
when prior exceeds budget, rank ordering rules. No contract joins both ledgers, so
non-borrowing is shown only per function, not enforced jointly."""
import copy
import hashlib
import unittest

LIMITS = {'AB': 200, 'C': 300}
SCAN_CAP = 400
SOFT_BUDGET = 400
PRIOR = 100
KEYS = {'fits', 'needed_bytes', 'remaining_bytes', 'count', 'reason'}


def digest(tag):
    return hashlib.sha256(b'synthetic-' + tag).hexdigest()


def scan_state(final_expected, cap=SCAN_CAP, failed_received=130):
    """Failed AB attempt with an oversized chunk, then a received C retry."""
    return {'cap': cap, 'attempts': [
        dict(pool='AB', rank=1, series='s1', expected=100,
             received=failed_received, started=0.0, ended=1.0,
             status='failed'),
        dict(pool='C', rank=2, series='s1', expected=final_expected,
             received=final_expected, started=2.0, ended=3.0,
             status='received', sha256=digest(b'scan'))]}


def item(name, kind, size, present=False, verified=False, tag=None):
    return dict(artifact=name, kind=kind, sha256=digest(tag or name.encode()),
                size=size, present=present, verified=verified)


def base_items():
    """Needs 250 bytes; the verified present archive is reused."""
    return [item('w1', 'wheel', 150), item('m1', 'weight', 100),
            item('a1', 'archive', 999, present=True, verified=True)]


def plan_a():
    return base_items()                                   # needs 250


def plan_b():
    return base_items() + [item('a2', 'archive', 100, present=True)]  # 350


def plan_exact():
    return base_items() + [item('a2', 'archive', 50, present=True)]   # 300


def meter(state, cap=SCAN_CAP):
    return subject26.validate_meter(state, cap, copy.deepcopy(LIMITS))


def plan(items, budget=SOFT_BUDGET, prior=PRIOR):
    result = subject30.check_install_plan(items, budget, prior)
    if not isinstance(result, dict) or set(result) != KEYS:
        raise AssertionError('plan result does not match contract keys')
    return result


class SeparateLedgersTest(unittest.TestCase):

    def test_case_a_scan_over_software_fits(self):
        # Scan spends 430 > 400; software spends 100 + 250 = 350 <= 400.
        with self.assertRaises(ValueError):
            meter(scan_state(300))
        soft = plan(plan_a())
        self.assertIs(soft['fits'], True)
        self.assertEqual(soft['needed_bytes'], 250)
        self.assertEqual(soft['remaining_bytes'], SOFT_BUDGET - PRIOR)

    def test_case_b_scan_fits_software_over(self):
        # Scan spends 330 <= 400; software spends 100 + 350 = 450 > 400.
        self.assertEqual(meter(scan_state(200)), 330)
        soft = plan(plan_b())
        self.assertIs(soft['fits'], False)
        self.assertEqual(soft['needed_bytes'], 350)

    def test_equal_aggregate_does_not_mask_either_overage(self):
        agg_a = 430 + PRIOR + 250
        agg_b = meter(scan_state(200)) + PRIOR + plan(plan_b())['needed_bytes']
        combined = SCAN_CAP + SOFT_BUDGET
        self.assertEqual(agg_a, agg_b)
        self.assertLessEqual(agg_b, combined)  # a pooled check would pass
        # Case B: 70 bytes of scan room must not absorb a 50-byte software overage.
        self.assertGreater(SCAN_CAP - 330, PRIOR + 350 - SOFT_BUDGET)
        self.assertIs(plan(plan_b())['fits'], False)
        # Case A: 50 bytes of software room must not absorb a 30-byte scan overage.
        self.assertGreater(SOFT_BUDGET - PRIOR - 250, 430 - SCAN_CAP)
        with self.assertRaises(ValueError):
            meter(scan_state(300))

    def test_no_borrowing_through_inflated_limits(self):
        # Passing the pooled cap to the meter must be refused as a cap mismatch.
        with self.assertRaises(ValueError):
            meter(scan_state(300), cap=SCAN_CAP + SOFT_BUDGET)
        # Software alone, offered only its own budget, still fails in case B
        # even though the scan side has unused room.
        self.assertIs(plan(plan_b(), budget=SOFT_BUDGET)['fits'], False)

    def test_prior_failed_bytes_counted_on_both_sides(self):
        # Scan: oversized failed chunk counted unclamped (130, not 100).
        self.assertEqual(meter(scan_state(200)), 330)
        self.assertNotEqual(meter(scan_state(200)), 300)
        # Scan: failed bytes alone push the total past the cap.
        with self.assertRaises(ValueError):
            meter(scan_state(100, failed_received=301))
        # Software: prior failed bytes alone exceed budget with nothing new needed.
        reuse_only = [item('a1', 'archive', 999, present=True, verified=True)]
        soft = plan(reuse_only, prior=SOFT_BUDGET + 1)
        self.assertIs(soft['fits'], False)
        # Software: prior shifts an otherwise fitting plan over budget.
        self.assertIs(plan(plan_a(), prior=0)['fits'], True)
        self.assertIs(plan(plan_a(), prior=151)['fits'], False)

    def test_exact_caps_pass_on_both_sides(self):
        self.assertEqual(meter(scan_state(270)), SCAN_CAP)
        soft = plan(plan_exact())
        self.assertIs(soft['fits'], True)
        self.assertEqual(PRIOR + soft['needed_bytes'], SOFT_BUDGET)
        self.assertIs(plan(plan_exact(), prior=PRIOR + 1)['fits'], False)

    def test_guards_and_no_leak_or_mutation(self):
        items, state = plan_b(), scan_state(200)
        items_before, state_before = copy.deepcopy(items), copy.deepcopy(state)
        soft = plan(items)
        meter(state)
        self.assertEqual(items, items_before)
        self.assertEqual(state, state_before)
        text = repr(soft)
        for row in items_before:
            self.assertNotIn(row['sha256'], text)
        self.assertIsInstance(soft['reason'], str)
        self.assertIsInstance(soft['count'], int)
        # Consistent aliases use one download, conflicting aliases are refused.
        twin = base_items() + [item('w2', 'wheel', 150, tag=b'w1')]
        self.assertEqual(plan(twin), plan(base_items()))
        twin[-1]['present'] = True
        self.assertIs(plan(twin)['fits'], False)
        # Booleans are not ints on either side.
        bool_row = base_items()
        bool_row[0]['size'] = True
        self.assertIs(plan(bool_row)['fits'], False)
        bad_state = scan_state(200)
        bad_state['attempts'][0]['expected'] = True
        with self.assertRaises(ValueError):
            meter(bad_state)

    def test_error_text_carries_no_raw_values(self):
        try:
            meter(scan_state(300))
        except ValueError as exc:
            message = str(exc)
        else:
            self.fail('scan overage was accepted')
        for raw in ('430', '300', '130', 's1', digest(b'scan')):
            self.assertNotIn(raw, message)