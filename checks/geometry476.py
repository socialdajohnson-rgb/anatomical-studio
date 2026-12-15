"""Isolated synthetic inference and viewer test bench. Run via replay476.sh."""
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

targets={}
for base,pairs in [(328,[(0,1),(2,3),(4,5),(2,5),(3,4),(6,7),(8,11),(9,11),(10,11),(8,9),(6,10),(0,7)]),
                   (367,[(0,4),(1,2),(2,3),(2,5),(6,0),(7,11),(11,8),(9,1),(9,6),(10,0),(10,1),(3,1)])]:
    for n,(a,b) in enumerate(pairs):
        targets[base+n]=[]
        targets[base+n+12]=[base+n]
        targets[base+n+24]=[base+a,base+b]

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
    a,b,c=[str(n)*64 for n in range(3)]
    assert module(328).route(['a','c'],{3:['c'],1:['a','b']})==[1,3]
    files=[dict(part=1,role=k,digest=h,bytes=2) for k,h in zip(('plan','labels','checkpoint'),(a,b,c))]
    assert module(329).inventory([1],files)==[c]
    reject(module(329).inventory,[1],files+files[:1])
    box=[[1,2,3],[4,6,5]]
    affine=[[0,-2,1,5],[3,0,0,8],[0,0,4,-9],[0,0,0,1]]
    cropped=module(330).crop_grid([5,7,9],box,affine)
    assert cropped==[[3,4,2],[[0,-2,1,4],[3,0,0,11],[0,0,4,3],[0,0,0,1]]]
    assert module(331).uncrop([[2,3,1]],box,[5,7,9])==[[3,5,4]]
    reject(module(331).uncrop,[[3,3,1]],box,[5,7,9])
    for n,m in itertools.product(range(1,10),repeat=2):
        for k in range(m):
            expect=min(range(n),key=lambda j:(abs((2*j+1)*m-(2*k+1)*n),-j))
            assert module(332).nearest([n]*3,[m]*3,[k]*3)==[expect]*3
        reject(module(332).nearest,[n]*3,[m]*3,[m]*3)
    assert module(333).scaled_grid([2,6,4],[4,1,3],[3,0,1],[4,3,2])==[[2,2,6],[2,0.5,2.5]]
    for counts in itertools.product(range(3),repeat=3):
        names=['left','right','third']
        hist={k:n for k,n in enumerate(counts,1) if n}
        hist[0]=7-sum(counts)
        out=module(335).count_labels(hist,dict(zip(names,[1,2,3])),7)
        assert out==dict(zip(names,counts))
        assert module(334).classify(out,7)==('complete' if min(counts) else 'partial' if max(counts) else 'empty')
    events=[dict(phase=p,interfaces=['lo'],telemetry=False,network_calls=0) for p in ['before','during','after']]
    assert module(336).isolation(events) is True
    for e in events:
        e['network_calls']=1
        reject(module(336).isolation,events)
        e['network_calls']=0
    assert module(337).peaks([dict(ms=1,rss=7,scratch=0),dict(ms=4,rss=5,scratch=9)])==dict(peak_rss=7,peak_scratch=9,duration_ms=3)
    run=dict(source=a,settings=b,weights=c,outputs=dict(left=a,right=b,third=c),elapsed_ms=1)
    assert module(338).same_run(run,dict(run,elapsed_ms=9))
    assert not module(338).same_run(run,dict(run,weights=a))
    times=[dict(kind='start',ms=7),dict(kind='success',ms=16)]
    assert module(339).terminal(times,9)==9
    reject(module(339).terminal,times,8)
    shape=[2,3,4]
    for i,(z,y,x) in enumerate(itertools.product(range(2),range(3),range(4))):
        mask=[int(j==i) for j in range(24)]
        point=[z,y,x]
        assert module(368).focus(shape,mask)==point
        assert module(373).edges(shape,mask)==[z==0,z==1,y==0,y==2,x==0,x==3]
        assert module(377).transpose(shape,mask).index(1)==x*6+y*2+z
        raw=bytes(mask)
        assert module(376).decode(shape,raw,hashlib.sha256(raw).hexdigest())==mask
        reject(module(376).decode,shape,raw,a)
        for axis,(r,col) in enumerate([(y,x),(1-z,x),(1-z,y)]):
            counts=module(367).index(shape,mask)[axis]
            idx=point[axis]
            assert sum(counts)==counts[idx]==1
            if idx:
                assert module(371).jump(counts,0,1)==idx
            frame=module(369).pixels(shape,mask,axis,idx)
            assert sum(map(sum,frame))==frame[r][col]==1
            assert module(370).pick(shape,axis,idx,r,col)==point
            assert module(372).outline(frame)==frame
    assert module(368).focus(shape,[1]+[0]*22+[1])==[0,0,0]
    binding=dict(viewer=a,receipt=b,source=c,mask=b,build=a)
    assert module(374).bind(binding,binding)
    for key in binding:
        reject(module(374).bind,binding,dict(binding,**{key:'e'*64}))
    for answers in itertools.product(['clipped','complete','uncertain','unchecked'],repeat=3):
        state='flagged' if 'clipped' in answers else 'recorded' if answers.count('complete')==3 else 'pending'
        saved=dict(viewer=a,receipt=b,answers=list(answers))
        kept=module(378).merge(saved,dict(saved,answers=['unchecked']*3))
        assert kept==list(answers) and module(375).status(kept)==state
        reject(module(378).merge,saved,dict(saved,viewer=c))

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
