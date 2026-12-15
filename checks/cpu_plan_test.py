"""AS-274 offline constraints and payload controls."""
import json
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from cpu_plan import constraints,report


def sample(req):
    return {'torch':dict(version='2.15.0+cpu',python='>=3.10',requires=[]),
            'other':dict(version='1',python='>=3',requires=req)}


class CpuPlan(unittest.TestCase):
    def test_snapshot(self):
        result=report()
        self.assertEqual(result,json.loads((ROOT/'evidence/AS-274.json').read_text()))
        self.assertEqual(result['setup_bytes_through_274'],129739296+20989+431099+35446)
        self.assertEqual(result['new_root_wheel_bytes'],209530490+291096)
        self.assertEqual(len(result['unresolved']),37)
        self.assertEqual(result['stage'],'partial')

    def test_conflicts(self):
        for req in ['torch<2.3','nvidia-driver','triton','cuda-lib','other @ https://invalid.example',
                    'unsafe[extra]']:
            with self.assertRaises(ValueError):
                constraints(sample([req]))
        records=sample([])
        records['torch']['python']='>=99'
        with self.assertRaises(ValueError):
            constraints(records)

    def test_markers(self):
        rows=sample(['torch>=2.1.2,!=2.9.*','torch<2.3; extra=="intel-macos"',
                     'Some_Name>=2','some-name<3'])
        self.assertEqual(constraints(rows),{'some-name':['<3','>=2']})


if __name__=='__main__':
    unittest.main()
