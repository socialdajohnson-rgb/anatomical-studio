"""Isolated synthetic mask and layer test bench. Run via replay553.sh."""
import hashlib
import importlib
import itertools
import json
import socket
import sys
import types
import unittest

assert sys.flags.isolated and __debug__ and {n for _,n in socket.if_nameindex()}=={'lo'}
sys.path.insert(0,'/src')
def module(i):
    return importlib.import_module(f'm{i}')

targets={i:[] for i in range(480,492)}
targets.update({i:[i-12] for i in range(492,504)})
targets.update(enumerate([(480,481),(482,481),(481,483),(483,484),(485,486),(486,491),
                          (487,488),(488,481),(489,490),(481,491),(482,486)],504))

def exercise(i,mutant=None):
    suite=module(i)
    names=['subject'] if len(targets[i])==1 else ['subjectA','subjectB']
    for name,j in zip(names,targets[i]):
        target=module(j)
        if j==mutant:
            target=types.SimpleNamespace(**{k:lambda *a,**b:None for k,v in vars(target).items()
                                          if callable(v) and not k.startswith('_')})
        setattr(suite,name,target)
    tests=unittest.defaultTestLoader.loadTestsFromModule(suite)
    r=unittest.TestResult()
    tests.run(r)
    issues=[[t.id(),msg.strip().splitlines()[-1][:132]] for t,msg in r.failures+r.errors+r.expectedFailures+r.skipped]
    issues.extend([t.id(),'unexpected success'] for t in r.unexpectedSuccesses)
    return r.testsRun,issues

def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(fn.__name__)

def independent():
    from pathlib import Path
    # Spatial increments and origin in quarter millimetres, preserving exact integers.
    matrix=module(489).basis([[0,3,0],[-5,0,0],[0,0,-8]],[92,-64,124])
    assert matrix==[[0,5,0,-92],[-3,0,0,64],[0,0,-8,124],[0,0,0,1]]
    assert module(490).corners([50,44,10],matrix)==[
        [5*y-92,64-3*x,124-8*z] for x,y,z in itertools.product([-.5,49.5],[-.5,43.5],[-.5,9.5])]
    # Use only immutable synthetic fixture copies pinned by AS-552.
    keys=['left','right','third']
    step=set(itertools.product(range(4,14),range(3,12),range(2,9)))
    step.update(itertools.product(range(14,19),range(7,12),range(6,9)))
    wing=set(itertools.product(range(9,16),range(25,38),range(12,23)))
    wing.update(itertools.product(range(11,16),range(20,25),range(16,21)))
    tower=set(itertools.product(range(31,45),range(14,23),range(7,16)))
    tower.update(itertools.product(range(34,38),range(17,22),range(16,20)))
    edits=set(itertools.product([19],range(7,12),range(6,9)))
    extra={(9,25,12)}
    # Test the offset API against the first 29 planes (63800 voxels).
    # The last plane is background and still participates in the byte check.
    assert all(k<29 for x,y,k in step|wing|tower|edits|extra)
    prior={}
    for fixture in ('Calibration','Edited','Overlap'):
        header,data=Path('/src',fixture+'.seg.nrrd').read_bytes().split(b'\n\n',1)
        meta=dict(line.split(':=',1) for line in header.decode('ascii').splitlines() if ':=' in line)
        records=[dict(name=k,layer=int(meta[f'Segment{i}_Layer']),value=int(meta[f'Segment{i}_LabelValue'])) for i,k in enumerate(keys)]
        mapping=module(480).layers(records[::-1])
        overlap=fixture=='Overlap'
        assert mapping=={'left':[0,1],'right':[int(overlap),2],'third':[0,3]}
        size=2 if overlap else 1
        assert len(data)==66000*size
        expected=[step if fixture=='Calibration' else step|edits|(extra if overlap else set()),wing,tower]
        # The full fixture exceeds the reference API's 65536 byte cap. Three
        # 10-plane slabs cover it exactly, even at two bytes per voxel.
        for z in (0,10,20):
            shape=[50,44,10]
            sizes=([2] if overlap else [])+shape
            kinds=(['list'] if overlap else [])+['domain']*3
            assert module(487).axes(sizes,kinds)==[shape,size,0 if overlap else None]
            chunk=data[z*2200*size:(z+10)*2200*size]
            planes=module(488).split(sizes,0,chunk) if overlap else [chunk]
            decoded=module(481).unpack(mapping,planes)
            assert module(491).reopen(decoded,module(481).unpack(*module(482).pack(decoded)))==[]
            for name,points in zip(keys,expected):
                coords=[(x,y,k) for x,y,k in points if z<=k<z+10]
                mask=bytearray(22000)
                for x,y,k in coords:
                    mask[(k-z)*2200+y*50+x]=1
                assert decoded[name]==bytes(mask)
                box=module(483).extent(shape,decoded[name])
                if coords:
                    assert module(484).shift(box,[0,0,z],[50,44,29])==[
                        v for axis in zip(*coords) for v in (min(axis),max(axis))]
                else:
                    assert box is None
            if z in prior:
                assert module(486).untouched(prior[z],decoded,'left')
                added,removed=module(485).changes(prior[z]['left'],decoded['left'])
                changed=edits if fixture=='Edited' else extra
                assert added==sorted((k-z)*2200+y*50+x for x,y,k in changed if z<=k<z+10) and not removed
                assert module(491).reopen(prior[z],decoded)==(['left'] if added else [])
            prior[z]=decoded
    reject(module(488).split,[2,50,44,30],0,bytes(132000))
    reject(module(484).shift,[0]*6,[10001,0,0],[30000,1,1])
    reject(module(481).unpack,mapping,[bytes([255]),bytes([0])])
    reject(module(491).reopen,decoded,dict(decoded,left=bytearray(decoded['left'])))
    reject(module(489).basis,[[1,0,0]]*3,[0,0,0])

independent()
out={}
for i,deps in targets.items():
    try:
        n,issues=exercise(i)
        out[i]=dict(checks=n,failures=len(issues),examples=issues[:3],
                    insensitive=[j for j in deps if not exercise(i,j)[1]] if not issues else [])
    except Exception as exc:
        out[i]=dict(error=type(exc).__name__)
print(json.dumps(out))
