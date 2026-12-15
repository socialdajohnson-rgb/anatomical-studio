"""PM probes and isolated synthetic reference tests. Only run in the AS-403 sandbox."""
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

targets={i:[i-17] for i in range(300,311)}
targets.update(enumerate([(277,278),(277,281),(278,288),(291,279),(287,280),(287,285),
                          (282,283),(286,284),(286,281),(289,290),(292,293),(293,289),
                          (291,285),(279,282),(287,291)],311))
def exercise(i,mutant=None):
    suite=module(i)
    for name,j in zip(('subject',) if i<311 else ('subjectA','subjectB'),targets[i],strict=True):
        target=module(j)
        if j==mutant:
            target=types.SimpleNamespace(**{k:lambda *a,**b:None for k,v in vars(target).items()
                                          if callable(v) and not k.startswith('_')})
        setattr(suite,name,target)
    tests=unittest.defaultTestLoader.loadTestsFromModule(suite)
    result=unittest.TestResult()
    tests.run(result)
    problems=result.failures+result.errors+result.expectedFailures+result.skipped
    issues=[[t.id(),msg.strip().splitlines()[-1][:112]] for t,msg in problems]
    issues.extend([t.id(),'unexpected success'] for t in result.unexpectedSuccesses)
    return result.testsRun,issues

def independent():
    for code in range(256):
        bits=[(code>>i)&1 for i in range(8)]
        mask=[[bits[:2],bits[2:4]],[bits[4:6],bits[6:]]]
        assert module(290).corners(mask,[[0,0,0]])==[code]
        assert module(289).cells(mask)==([] if code in (0,255) else [[0,0,0]])
        assert module(293).threshold(mask,0)==mask
        assert module(293).threshold(mask,1)==[[[0,0],[0,0]],[[0,0],[0,0]]]
        if code:
            start,sub=module(291).crop(mask)
            assert module(279).restore(sub,start,[2,2,2])==mask
    for index,p in enumerate(itertools.product(range(2),range(3),range(4))):
        m=module(277).reshape_mask(bytes(int(i==index) for i in range(24)),[2,3,4])
        z,y,x=p
        assert m[z][y][x]==1 and module(278).bounds(m)==[list(p),list(p)]
        assert module(285).centroid(m,[2,3,5])==[2*z,3*y,5*x]
        assert module(283).area(module(282).exposed(m),[2,3,5])==62
        for axes in itertools.permutations(range(3)):
            perm=module(286).transpose(m,list(axes))
            assert module(284).volume(perm,[2,3,5])==30
            assert module(281).occupancy(perm)==[[int(v==p[a]) for v in range((2,3,4)[a])] for a in axes]
    assert module(292).apply_rows([[[1]],[[1]]],[[2,-3],[3,-2]])==[[[-1]],[[1]]]

independent()
out={}
for i,deps in targets.items():
    n,issues=exercise(i)
    out[i]=dict(checks=n,failures=len(issues),examples=issues[:3],
                insensitive=[j for j in deps if not exercise(i,j)[1]] if not issues else [])
print(json.dumps(out))
