"""Purely synthetic AS-233 regression. Does not start Blender or open a scan."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
import synthetic_study as study


class SyntheticStudy(unittest.TestCase):
    def test_complete_synthetic_repeat(self):
        with tempfile.TemporaryDirectory(dir=root/'runs') as d:
            path = Path(d)
            study.build(path)
            report = json.loads((path/'study.json').read_text())
            self.assertEqual(report,json.loads((root/'evidence/AS-233-study.json').read_text()))
            with np.load(path/'geometry.npz',allow_pickle=False) as arrays:
                for name in study.NAMES:
                    v = arrays[name]
                    faces = arrays[name+'_tri']
                    n = arrays[name+'_normals']
                    np.testing.assert_allclose(np.linalg.norm(n,axis=1),1,atol=1e-6)
                    a,b,c = v[faces].transpose(1,0,2)
                    normal = np.cross(b-a,c-a)
                    alignment = np.einsum('ij,ij->i',normal,n[faces].mean(1))
                    self.assertTrue((alignment>0).all(),name)

    def test_touching_boundary_fails(self):
        for axis in range(3):
            for face in (0,2):
                idx = [1,1,1]
                idx[axis] = face
                x = -np.ones((3,3,3))
                x[tuple(idx)] = 1
                with self.assertRaisesRegex(ValueError,'cropped'):
                    study.surface(x,np.eye(4))

if __name__ == '__main__':
    unittest.main()
