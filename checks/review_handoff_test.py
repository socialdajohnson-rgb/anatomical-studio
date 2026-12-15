"""Independent AS-235 controls. Recompute synthetic record bindings from the byte spec."""
from copy import deepcopy
from hashlib import sha256
import itertools
from pathlib import Path
import sys
import unittest
sys.path.append(str(Path(__file__).resolve().parents[1]/'tools'))
from synthetic_case import make_case
from case_stage import authorize_stage
from review_handoff import screen
from freeze_state import assess_freeze


def hash_text(text):
    return sha256(text.encode('ascii')).hexdigest()


def fixture(slot):
    source,config = hash_text('source-'+slot),hash_text('cfg')
    test = make_case(seed=ord(slot))
    names = ('axial','coronal','sagittal')
    views = []
    for name,extent in zip(names,(12,512,384)):
        digest = hash_text('sample-'+name)
        binding = hash_text(chr(31).join(['as169-view-v1',name,source,config,digest,'1',str(extent)]))
        views.append(dict(view=name,index=1,extent=extent,output_digest=digest,
                          source_digest=source,config_hash=config,binding=binding))
    review = hash_text('|'.join(rec['binding'] for rec in views))
    flags = {k:dict.fromkeys(names,'complete') for k in ('kidney_left','kidney_right','spleen')}
    if slot=='C':
        flags.update(chest='complete',abdomen='complete',pelvis='complete',
                     defacing_preserved_chest=True)
    return dict(slot=slot,plan=test['plan'],headers=test['headers'],
                syntaxes=['1.2.840.10008.1.2.1'],budget=2**30,source=source,config=config,
                views=views,observations=dict(slot=slot,review_digest=review,flags=flags))


class Handoff(unittest.TestCase):
    def test_all_observations(self):
        for slot in 'ABC':
            case = fixture(slot)
            self.assertEqual(screen(**case),'ready_for_manager')
            self.assertEqual(screen(**dict(case,observations=None)),'pending')
            for organ,view in itertools.product(('kidney_left','kidney_right','spleen'),
                                                ('axial','coronal','sagittal')):
                for status,expected in [('unknown','pending'),('incomplete','reject'),(True,'reject')]:
                    trial = deepcopy(case)
                    trial['observations']['flags'][organ][view] = status
                    self.assertEqual(screen(**trial),expected)
            for field in ('manager_approved','automatic','inferred'):
                trial = deepcopy(case)
                trial['observations']['flags'][field] = True
                self.assertEqual(screen(**trial),'reject')
        for name in ('chest','abdomen','pelvis'):
            trial = fixture('C')
            trial['observations']['flags'][name] = 'unknown'
            self.assertEqual(screen(**trial),'pending')
        for invalid in (None,False,1,'true'):
            trial = fixture('C')
            trial['observations']['flags']['defacing_preserved_chest'] = invalid
            self.assertEqual(screen(**trial),'reject')

    def test_cross_case_and_stale_evidence(self):
        case = fixture('A')
        for key,value in [('source',hash_text('another')),('config',hash_text('changed')),
                          ('observations',fixture('B')['observations']),('views',case['views'][:2]),
                          ('slot','B')]:
            self.assertEqual(screen(**dict(case,**{key:value})),'evidence_hold')
        trial = deepcopy(case)
        trial['views'].reverse()
        self.assertEqual(screen(**trial),'ready_for_manager')
        for key,value in [('index',2),('view','coronal'),('output_digest',hash_text('changed')),
                          ('note','not-allowed')]:
            trial = deepcopy(case)
            trial['views'][0][key] = value
            self.assertEqual(screen(**trial),'evidence_hold')
        # Rebinding a new output to the same source still invalidates the old review.
        row = case['views'][0]
        row['output_digest'] = hash_text('new output')
        row['binding'] = hash_text(chr(31).join(['as169-view-v1','axial',case['source'],
                                   case['config'],row['output_digest'],'1','12']))
        self.assertEqual(screen(**case),'evidence_hold')
        self.assertEqual(screen(**dict(case,observations=None)),'pending')

    def test_complete_screen_cannot_override_technical_faults(self):
        for fault in ('missing','duplicate','mixed_frame','scout','shift','inconsistent_spacing',
                      'unknown_age','zero_scale','multiframe'):
            broken = make_case(fault,ord('A'))
            trial = dict(fixture('A'),headers=broken['headers'])
            self.assertEqual(screen(**trial),'technical_hold')
        for bad in (0,True,1):
            self.assertEqual(screen(**dict(fixture('A'),budget=bad)),'technical_hold')
        trial = fixture('B')
        trial['headers'][0]['RescaleSlope'] = 1e38
        self.assertEqual(screen(**trial),'technical_hold')

    def test_reserved_stage(self):
        digest = hash_text('v1')
        artifact = dict(digest=digest,verified=True)
        for phase in ('intake','development','scoring','delivery'):
            for op in ('inventory','header','visual_coverage','calibrate','segment','render','compare','reopen'):
                decision,_ = authorize_stage('C',phase,op,digest,artifact)
                allowed = {'intake':('inventory','header','visual_coverage'),'development':(),
                           'scoring':('segment','render','compare'),'delivery':('reopen',)}
                self.assertEqual(decision=='allow',op in allowed[phase])
                if phase in ('scoring','delivery'):
                    self.assertEqual(authorize_stage('C',phase,op,hash_text('v2'),artifact)[0],'deny')
        select = [dict(kind='select',case=c,source=hash_text(c)) for c in 'ABC']
        dev = [dict(kind='develop',case=c) for c in 'AB']
        freeze = dict(kind='freeze',version=digest)
        score = dict(kind='score',case='C',source=hash_text('C'),repeat=1,version=digest)
        history = select+dev+[freeze,score]
        self.assertTrue(assess_freeze(history)['ok'])
        again = history+[dict(kind='revise')]+dev+[dict(freeze,version=hash_text('v2'))]
        self.assertTrue(assess_freeze(again)['reserved_exposed'])
        self.assertFalse(assess_freeze(again+[dict(score,version=hash_text('v2'))])['ok'])


if __name__=='__main__':
    unittest.main()
