"""AS-124 independent controls for the three offline intake modules."""
import itertools
import json
from pathlib import Path
import sys
import unittest
from copy import deepcopy

sys.path.append(str(Path(__file__).resolve().parents[1]/'tools'))
from case_selection import choose
from series_identity import verify_identity
from pixel_budget import pixel_budget

def order():
    pools={}
    for name,subjects in [('AB','aabc'),('C','bd')]:
        pools[name]=[dict(rank=i,series=f'CANARY-{name}-{i}',subject=k,images=4,bytes=160)
                     for i,k in enumerate(subjects,1)]
    return dict(pools=pools)

def event(slot,rank,outcome='accepted'):
    return dict(slot=slot,rank=rank,outcome=outcome)

def series(n=3):
    plan=dict(SeriesInstanceUID='1.1',StudyInstanceUID='2.1',count=n)
    base=dict(SeriesInstanceUID='1.1',StudyInstanceUID='2.1',FrameOfReferenceUID='3.1',
              Modality='CT',ImageType=['ORIGINAL','PRIMARY'],Rows=7,Columns=11,BitsAllocated=16,
              BitsStored=12,HighBit=11,PixelRepresentation=1,SamplesPerPixel=1,
              PhotometricInterpretation='MONOCHROME2',RescaleSlope=1,RescaleIntercept=-2,
              TransferSyntaxUID='1.9')
    return plan,[dict(deepcopy(base),SOPInstanceUID=f'4.{i}') for i in range(n)]

class Selection(unittest.TestCase):
    def test_history(self):
        q=order()
        previous=deepcopy(q)
        done=[event('A',1),event('B',3),event('C',2)]
        for i,expected in enumerate(done):
            for slot in 'ABC':
                got=choose(q,slot,done[:i])
                if slot==expected['slot']:
                    self.assertTrue(got['ok'])
                    self.assertEqual(got['rank'],expected['rank'])
                else:
                    self.assertFalse(got['ok'])
                self.assertNotIn('CANARY',json.dumps(got))
        for slot in 'ABC':
            self.assertFalse(choose(q,slot,done)['ok'])
        self.assertEqual(previous,q)

    def test_skip_and_reject(self):
        hist=[event('A',1,'rejected')]
        self.assertEqual(choose(order(),'A',hist)['rank'],3)
        self.assertEqual(choose(order(),'A',hist+[event('A',3,'rejected')])['reason'],'rejection_limit')
        for h in ([event('A',3)],[event('A',True)],[event('A',1),event('A',2)], [event([],1)]):
            self.assertFalse(choose(order(),'B',h)['ok'])

    def test_duplicate_across_pools(self):
        q=order()
        q['pools']['C'][1]['series']=' CANARY-AB-1 '
        self.assertFalse(choose(q,'A',[])['ok'])

class Identity(unittest.TestCase):
    def test_order_invariance_and_scout(self):
        p,h=series()
        for seq in itertools.permutations(h):
            self.assertTrue(verify_identity(p,list(seq))['ok'])
        for tag in (' scOut ', 'localizer', 'SCOUT'):
            h[0]['ImageType']=('ORIGINAL',tag)
            self.assertFalse(verify_identity(p,h)['ok'])

    def test_coded_values_are_ascii(self):
        p,h=series()
        h[1]['ImageType']=['ORIGINAL','SCОUT']  # Cyrillic O
        self.assertFalse(verify_identity(p,h)['ok'])

    def test_identity_and_budget_are_independent(self):
        p,h=series()
        for k,v in [('StudyInstanceUID','2.2'),('SOPInstanceUID','4.0'),('SeriesInstanceUID','1.01'),
                    ('FrameOfReferenceUID','3.2'),('SeriesInstanceUID','1.٢'),('StudyInstanceUID',['CANARY'])]:
            trial=deepcopy(h)
            trial[1][k]=v
            checked=verify_identity(p,trial)
            self.assertFalse(checked['ok'])
            self.assertNotIn('CANARY',json.dumps(checked))
            self.assertTrue(pixel_budget(trial,['1.9'],5000)['ok'])

class Memory(unittest.TestCase):
    def test_boundaries(self):
        for n in [2,3,21,4096]:
            _,h=series(n)
            for a,b in [(7,11),(8192,8192)]:
                for i,x in enumerate(h):
                    x.update(Rows=a,Columns=b,RescaleIntercept=-i)
                units=n*a*b
                minimum=2*units+4*units+3*units+2*a*b
                for limit in (minimum-1,minimum,minimum+1):
                    out=pixel_budget(h,['1.9'],limit)
                    self.assertEqual(out['required_bytes'],minimum)
                    self.assertEqual(out['ok'],limit>=minimum)

    def test_invalid_values(self):
        p,h=series()
        for key,value in [('Rows',True),('HighBit',12),('RescaleSlope',0),('RescaleIntercept',float('nan')),
                          ('NumberOfFrames',2),('TransferSyntaxUID','1.10'),('BitsAllocated',16.0)]:
            trial=deepcopy(h)
            trial[1][key]=value
            result=pixel_budget(trial,['1.9'],5000)
            self.assertFalse(result['ok'])
            self.assertEqual(result['required_bytes'],0)

    def test_no_blank_syntax(self):
        _,h=series()
        for row in h: row['TransferSyntaxUID']=' '
        self.assertFalse(pixel_budget(h,[' '],5000)['ok'])

    def test_allocated_width_and_signedness(self):
        _,h=series()
        before=pixel_budget(h,['1.9'],5000)
        h[1].update(BitsStored=8,HighBit=7)
        self.assertEqual(pixel_budget(h,['1.9'],5000),before)
        h[1].update(PixelRepresentation=0)
        self.assertFalse(pixel_budget(h,['1.9'],5000)['ok'])

class SyntheticExamples(unittest.TestCase):
    def test_reviewed_data_only(self):
        from review_queue import load, examples, parse
        for n, func, field in [(16,choose,'rank'),(17,verify_identity,'ok'),(18,pixel_budget,'ok')]:
            state, raw = load(f'AS-{n+18:03}')
            self.assertEqual(state, 'reviewed')
            cases = list(examples(parse(raw), f'AS-{n:03}'))
            self.assertEqual(len(cases), 22)
            for name, args, expected in cases:
                with self.subTest(target=n, example=name):
                    original = deepcopy(args)
                    value = func(*args)[field]
                    self.assertEqual(args, original)
                    self.assertIs(type(value), type(expected))
                    self.assertEqual(value, expected)

if __name__=='__main__':
    unittest.main()
