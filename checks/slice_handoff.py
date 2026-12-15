"""AS-234 PM controls for the combined synthetic header checks. No reads of case data."""
import copy
import itertools
import math
from pathlib import Path
import random
import sys
import unittest
sys.path.append(str(Path(__file__).resolve().parents[1]/'tools'))
from series_identity import verify_identity
from series_gate import gate
from pixel_budget import pixel_budget
from synthetic_case import make_case
from slice_order import order_slices
from rescale_bounds import rescale_bounds
from plane_samples import plane_samples
import review_queue as q


def passes(case):
    plan, headers = case['plan'],case['headers']
    if not verify_identity(plan,headers)['ok'] or not gate(headers,plan['count'])['ok']:
        return False
    if not pixel_budget(headers,{'1.2.840.10008.1.2.1'},2**30)['ok']:
        return False
    try:
        order = order_slices(headers)['order']
    except ValueError:
        return False
    estimate = rescale_bounds([headers[i] for i in order])
    return estimate['ok'] and estimate['fits_float32']


def axial(z):
    return dict(ImageOrientationPatient=[1,0,0,0,1,0],ImagePositionPatient=[0,0,z],
                PixelSpacing=[.75,1.])


class Handoff(unittest.TestCase):
    def test_examples(self):
        state,raw = q.load('AS-046')
        self.assertIn(state,('review','reviewed'))
        for name,args,want in q.examples(q.parse(raw),'AS-029'):
            with self.subTest(case=name):
                if want=='error':
                    with self.assertRaises((TypeError,ValueError)):
                        make_case(*args)
                else:
                    self.assertIs(passes(make_case(*args)),want)

    def test_seeds_and_all_faults(self):
        faults = ('missing','duplicate','mixed_frame','scout','shift',
                  'inconsistent_spacing','unknown_age','zero_scale','multiframe')
        before = random.getstate()
        for seed in [0,1,2,11,19,37,123456,2**32-1]:
            for fault in (None,*faults):
                case = make_case(fault,seed)
                snapshot = copy.deepcopy(case)
                self.assertIs(passes(case),fault is None)
                self.assertEqual(snapshot,case)
                case['headers'].reverse()
                self.assertIs(passes(case),fault is None)
        self.assertEqual(before,random.getstate())

    def test_orientation_tolerance(self):
        rows = [axial(i) for i in range(3)]
        for h in rows:
            h['ImageOrientationPatient'][0] += 7.5e-7
        self.assertEqual(order_slices(rows)['order'],[0,1,2])
        rows[1]['PixelSpacing'][0] += 1e-12
        with self.assertRaisesRegex(ValueError,'inconsistent_spacing'):
            order_slices(rows)
        rows = [axial(i) for i in range(3)]
        for h,theta in zip(rows,[0,-8e-7,8e-7]):
            s,c = math.sin(theta),math.cos(theta)
            h['ImageOrientationPatient'] = [c,s,0,-s,c,0]
        for perm in itertools.permutations(rows):
            with self.assertRaisesRegex(ValueError,'inconsistent_orientation'):
                order_slices(list(perm))

    def test_scaling_every_stored_value(self):
        for bits,signed in itertools.product(range(1,17),(0,1)):
            start = -(2**(bits-1)) if signed else 0
            values = [i*1.25-2.75 for i in range(start,start+2**bits)]
            row = dict(BitsStored=bits,PixelRepresentation=signed,RescaleSlope=1.25,
                       RescaleIntercept=-2.75)
            result = rescale_bounds([row])
            self.assertEqual((result['min'],result['max']),(min(values),max(values)))
        self.assertFalse(rescale_bounds([dict(row,RescaleSlope=1e38)])['fits_float32'])
        self.assertFalse(rescale_bounds([dict(row,RescaleSlope=1e308)])['ok'])

    def test_navigation(self):
        for n,limit in itertools.product([2,3,4,5,9,22,64,65,128,8191,8192],range(3,65)):
            dims = [n,17,62]
            spacing = [1.25,.125,2]
            samples = plane_samples(dims,spacing,limit)
            for i,name in enumerate(('axial','coronal','sagittal')):
                axis = samples[name]
                idx = axis['indices']
                self.assertEqual(idx,sorted(set(idx)))
                self.assertEqual(len(idx),min(limit,dims[i]))
                self.assertEqual((idx[0],idx[-1]),(0,dims[i]-1))
                self.assertIn((dims[i]-1)//2,idx)
                self.assertEqual(axis['positions_mm'],[x*spacing[i] for x in idx])
                self.assertEqual(axis['extent_mm'],[dims[j]*spacing[j] for j in range(3) if j!=i])


if __name__ == '__main__':
    unittest.main()
