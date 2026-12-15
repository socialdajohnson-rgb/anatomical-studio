"""PM controls for AS-232. Uses inert JSON inputs and reviewed modules only."""
from pathlib import Path
import sys, unittest, itertools, copy, math
sys.path.append(str(Path(__file__).resolve().parents[1]/'tools'))
import voxel_frame as frame
import mask_overlap as masks
import restart_evidence as restart
import geometry_compare as geo
import freeze_state as freeze
import review_queue as q

def chunks(seq):
    for s in seq:
        yield bytes(int(c) for c in s)

def apply(n,a):
    if n==19:
        return frame.make_affine(*a)
    if n==20:
        return restart.decide(*a)['action']
    if n==22:
        return masks.compare_masks(chunks(a[0]),chunks(a[1]),*a[2:])['passed']
    if n==23:
        return geo.compare_geometry(*a)['passed']
    if n==31:
        return freeze.assess_freeze(*a)['ok']
    raise AssertionError(n)

def chunked(blob,n):
    for offset in range(0,len(blob),n):
        yield blob[offset:offset+n]

def physical():
    return dict(points=dict(left=[0,0,0],right=[0.1,0,0],top=[0,0,0.1],front=[0,0.1,0]),
                bounds={k:[-1,2,-3,4,-5,6] for k in geo.BOUND_LABELS})

class Independent(unittest.TestCase):
    def test_frame_round_trips(self):
        for axis in ([1+8e-7,0,0,0,1+8e-7,0],[1,0,0,8e-7,1,0],[.6,.8,0,0,0,1]):
            a=frame.make_affine(axis,[11,13,17],[.625,.75],2.5)
            for v in itertools.product((-1.5,0,1024.75),repeat=3):
                actual=frame.to_scene(a,v)
                for x,y in zip(frame.from_scene(a,actual),v):
                    self.assertAlmostEqual(x,y,places=8)
        # Direction (.6,.8,0), row (0,0,1), normalized cross (.8,-.6,0).
        for x,y in zip(frame.to_scene(a,[4,8,2]),[-.0168,-.0124,.022]):
            self.assertAlmostEqual(x,y,places=12)

    def test_reflected_frame(self):
        a=frame.make_affine([1,0,0,0,1,0],[0,0,0],[1,1],1)
        a[2][2]=-1
        with self.assertRaises(ValueError): frame.to_scene(a,[0,0,0])

    def test_exact_dice_and_grid(self):
        for step in (1e-110,1e200,10**400):
            grid=dict(shape=[1,1,1002],affine=[[step,0,0,0],[0,step,0,0],[0,0,step,0],[0,0,0,1]])
            left=bytes([1]*1000+[0,0])
            for shift in (0,1,2):
                right=bytes([0]*shift+[1]*1000+[0]*(2-shift))
                got=masks.compare_masks(chunked(left,7),chunked(right,19),grid,grid)
                self.assertEqual(got['passed'],shift<=1)
                self.assertEqual(got['dice'],(1000-shift)/1000)
            grid['affine'][1][1]=0
            with self.assertRaises(ValueError):
                masks.compare_masks(iter([left]),iter([left]),grid,grid)

    def test_excess_stops_without_exhaustion(self):
        g=dict(shape=[1,1,1],affine=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]])
        def over():
            yield b'\1'
            yield b'\0'
            raise AssertionError('read too far')
        with self.assertRaises(ValueError):
            masks.compare_masks(over(),iter([b'\1']),g,g)

    def test_restart_evidence(self):
        e=dict(task='AS-001',model='synthetic',base_sha='1'*40,packet_sha256='2'*64)
        rec=dict(e,attempt=1,status='returned',alive=False,manager_approved=True,tests_passed=True,
                 file_sha256='3'*64,response_sha256='3'*64)
        self.assertEqual(restart.decide(e,[rec],None)['action'],'ready')
        for key,value in [('attempt',2),('attempt',7),('alive',True),('file_sha256','4'*64),
                          ('manager_approved',False),('tests_passed',1),('status','running')]:
            self.assertEqual(restart.decide(e,[dict(rec,**{key:value})],'3'*64)['action'],'hold')
        self.assertEqual(restart.decide(dict(e,base_sha='1'*64),[dict(rec,base_sha='1'*64)],None)['action'],'hold')

    def test_all_faces(self):
        a=physical()
        for label,i,delta in itertools.product(geo.BOUND_LABELS,range(6),(.5,.50001)):
            b=copy.deepcopy(a)
            b['bounds'][label][i]+=delta
            self.assertEqual(geo.compare_geometry(a,b)['passed'],delta==.5)

    def test_submillimetre_reversal(self):
        a=physical()
        b=copy.deepcopy(a)
        b['points']['right'][0]*=-1
        self.assertEqual(geo.compare_geometry(a,b)['reason'],'reflection')
        b['points']['front'][1]*=-1
        self.assertEqual(geo.compare_geometry(a,b)['reason'],'left_right_reversal')

    def test_exposed_case_never_fresh(self):
        starts=[dict(kind='select',case=k,source=k.lower()*64) for k in 'ABC']
        dev=[dict(kind='develop',case=k) for k in 'AB']
        def lock(k):return dict(kind='freeze',version=k*64)
        def score(k,i,v):return dict(kind='score',case=k,repeat=i,version=v*64,source=k.lower()*64)
        rev=[dict(kind='revise')]
        self.assertFalse(freeze.assess_freeze(starts+dev+rev)['ok'])
        base=starts+dev+[lock('d')]
        runs=[score(k,i,'d') for k,i in itertools.product('ABC',(1,2))]
        for seq in itertools.permutations(runs):
            report=freeze.assess_freeze(base+list(seq))
            self.assertEqual((report['ok'],report['completed_runs']),(True,6))
        again=base+runs+rev+dev+[lock('e')]
        report=freeze.assess_freeze(again)
        self.assertTrue(report['reserved_exposed'])
        self.assertEqual(report['completed_runs'],0)
        self.assertFalse(freeze.assess_freeze(again+[score('C',1,'e')])['ok'])

    def test_contract_examples(self):
        for n in (19,20,22,23,31):
            state,raw=q.load(f'AS-{48 if n==31 else n+18:03}')
            self.assertIn(state,('review','reviewed'))
            for name,a,want in q.examples(q.parse(raw),f'AS-{n:03}'):
                with self.subTest(job=n,case=name):
                    before=copy.deepcopy(a)
                    try:
                        result=apply(n,a)
                    except ValueError:
                        result='error'
                    self.assertEqual(a,before)
                    if n==20:
                        # AS-038 predates the raw-response equality decision. Keep
                        # negative controls intact and test the former base twice.
                        for rec in a[1]:
                            if rec.get("file_sha256")=="f"*64 and rec.get("response_sha256")=="c"*64:
                                self.assertEqual(result,"hold")
                                rec["file_sha256"]=rec["response_sha256"]
                        result=apply(n,a)
                    if n==19 and type(want) is list:
                        self.assertEqual(len(result),4)
                        for row,expected in zip(result,want,strict=True):
                            for x,y in zip(row,expected,strict=True):
                                self.assertAlmostEqual(x,y,places=12)
                    else:
                        self.assertEqual(result,want)

if __name__=='__main__':
    unittest.main()
