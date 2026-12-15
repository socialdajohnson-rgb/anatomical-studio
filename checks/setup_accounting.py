"""Independent PM tests of setup-only planning. Offline and no scan files."""
from copy import deepcopy
from hashlib import sha256
from itertools import permutations,product
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from install_plan import check_install_plan
import review_queue as q
import setup_baseline as baseline


def row(name, digest, size, state):
    return dict(artifact=name,kind='wheel',sha256=digest*64,size=size,
                present=state>0,verified=state==2)


class Setup(unittest.TestCase):
    def test_examples(self):
        state,raw = q.load('AS-047')
        self.assertIn(state,('review','reviewed'))
        cases = list(q.examples(q.parse(raw),'AS-030'))
        self.assertEqual(len(cases),21)
        for name,args,want in cases:
            with self.subTest(case=name):
                before = deepcopy(args)
                self.assertIs(check_install_plan(*args)['fits'],want)
                self.assertEqual(before,args)

    def test_unique_accounting(self):
        for x,y in product(range(3),repeat=2):
            a = row('first','a',17,x)
            b = row('second','b',31,y)
            need = (17 if x!=2 else 0)+(31 if y!=2 else 0)
            for plan in permutations([a,b,dict(a,artifact='alias')]):
                for delta in [-1,0,1]:
                    prior = 1 << 54
                    result = check_install_plan(list(plan),prior+need+delta,prior)
                    self.assertIs(result['fits'],delta>=0)
                    self.assertEqual(result['needed_bytes'],need)
                    self.assertEqual(result['count'],2)
                    self.assertEqual(result['remaining_bytes'],max(0,need+delta))

    def test_alias_conflicts(self):
        base = row('base','a',100,0)
        other = dict(base,artifact='other')
        for patch in [dict(kind='archive'),dict(size=99),dict(present=True),
                      dict(verified=True,present=True),dict(verified=True)]:
            for plan in permutations([base,dict(other,**patch)]):
                self.assertFalse(check_install_plan(list(plan),1000,0)['fits'])
        for last in [other,dict(other,sha256='c'*64)]:
            self.assertFalse(check_install_plan([base,other,last],1000,0)['fits'])

    def test_malformed_and_unknown(self):
        a = row('opaque','d',2,0)
        for patch in [dict(artifact='a\n'),dict(artifact='é'),dict(artifact='a'*65),
                      dict(size=None),dict(size=True),dict(verified=1),dict(kind=[]),
                      dict(sha256='A'*64),dict(identity='forbidden')]:
            result = check_install_plan([dict(a,**patch)],100,0)
            self.assertFalse(result['fits'])
            self.assertNotIn('forbidden',str(result))
            self.assertNotIn('opaque',str(result))
        self.assertFalse(check_install_plan([a],1,False)['fits'])

    def test_receipt_baseline(self):
        report = baseline.audit()
        self.assertEqual(report,json.loads((ROOT/'evidence/AS-236.json').read_text()))
        expected = 79_188_760+2_376_822+135_610+24_944_619+4_549_740+110_637+16_527_618
        self.assertEqual(report['setup_payload_bytes'],expected)
        self.assertEqual(report['remaining_at_baseline_bytes'],6*2**30-expected)

    def test_corrupt_and_redirected_files(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'runs') as temp:
            root = Path(temp)
            digest = sha256(b'test').hexdigest()
            path = root/'payload'
            path.write_bytes(b'test')
            self.assertEqual(baseline.checked_file(root,'payload',digest),4)
            (root/'redirect').symlink_to(path)
            with self.assertRaises(ValueError):
                baseline.checked_file(root,'redirect',digest)
            path.write_bytes(b'tampered')
            with self.assertRaises(ValueError):
                baseline.checked_file(root,'payload',digest)


if __name__ == '__main__':
    unittest.main()
