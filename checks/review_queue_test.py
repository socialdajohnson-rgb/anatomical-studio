"""Synthetic data only. Never import or run a worker artifact."""
from pathlib import Path
import unittest, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from unittest.mock import patch
import review_queue as q

class Reports(unittest.TestCase):
    def test_no_shared_mutation(self):
        doc=dict(target='AS-019',base=[{'x':[5]}],cases=[
            dict(name='a',set={'/0/x/0':10},expect=10),
            dict(name='b',set={},expect=5)])
        cases=list(q.examples(doc,'AS-019'))
        self.assertEqual(cases[0][1][0]['x'],[10])
        self.assertEqual(cases[1][1][0]['x'],[5])
        self.assertEqual(doc['base'][0]['x'],[5])
    def test_strict_json_and_paths(self):
        for b in (b'{"a":1,"a":2}', b'{"a":NaN}', b'{"z":1e999}'):
            with self.assertRaises(ValueError): q.parse(b)
        for key in ('/0/y','/-1','/0/../../x'):
            with self.assertRaises((ValueError,KeyError)): q.replace([{'x':3}],key,0)
    def test_review_consistency(self):
        r=dict(target='AS-019',verdict='clear',checks=['x']*4,findings=[])
        self.assertEqual(q.review(r,'AS-019'),'clear')
        with self.assertRaises(ValueError): q.review(r,'AS-020')
        r['verdict']='revise'
        with self.assertRaises(ValueError): q.review(r,'AS-019')
    def test_manual_decision_requires_exact_reviewed_receipt(self):
        for (job, target), (_, disposition) in q.DECISIONS.items():
            state, raw = q.load(job)
            self.assertEqual(state, 'reviewed')
            self.assertEqual(q.advisory(job,target,state,raw),disposition)
            for status, data in [('review',raw), ('reviewed',raw+b' ')]:
                if job == 'AS-052':
                    with self.assertRaises(ValueError):
                        q.advisory(job,target,status,data)
                else:
                    self.assertEqual(q.advisory(job,target,status,data),q.review(q.parse(raw),target))

    def test_reserved_integrations_stay_in_triage(self):
        def response(job):
            if job == 'AS-129':
                return 'review', b'def test_a(): pass'
            if job == 'AS-158':
                return 'review', b'import os'
            return 'queued', None
        with patch.object(q,'load',side_effect=response):
            states=q.integrations()
        self.assertEqual(len(states),50)
        self.assertEqual(states[129],'1 tests (unrun)')
        self.assertEqual(states[158],'inspect')
        self.assertNotIn(127,states)
        self.assertNotIn(159,states)

    def test_reviewed_suites_are_separate(self):
        raw=b'def test_example():pass'
        self.assertEqual(q.suite_state('review',raw),'1 tests (unrun)')
        self.assertEqual(q.suite_state('reviewed',raw),'1 tests (reviewed)')
        with self.assertRaises(ValueError):
            q.suite_state('reviewed',b'import os')

    def test_parse_only(self):
        self.assertIn('unrun',q.test_source(b'raise Exception("never run")\ndef test_x():pass'))
        with self.assertRaises(ValueError): q.test_source(b'import os\ndef test_x():pass')
if __name__=='__main__':
    unittest.main()
