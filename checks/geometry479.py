"""Isolated synthetic comparison and evidence test bench. Run via replay479.sh."""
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

targets=dict(enumerate([(407,406),(405,408),(408,406),(409,411),(410,412),(412,411),
                        (413,414),(413,415),(412,415),(414,409)],430))
targets.update({i:[] for i in range(440,452)})
targets.update({i:[i-12] for i in range(452,464)})
targets.update(enumerate([(440,441),(440,442),(441,448),(441,451),(441,442),(443,444),
                          (443,445),(443,446),(445,447),(446,447),(450,449),(450,443)],464))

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
    def digest(tag):
        return hashlib.sha256(tag.encode('ascii')).hexdigest()
    build={k:digest(k) for k in ('code','software','weights','device','options')}
    frozen=module(440).freeze(build)
    assert frozen==digest(json.dumps(build,sort_keys=True,separators=(',',':')))
    rows=[dict(case=c,repeat=r,process=f'p_{c}{r}',folder=f'f_{c}{r}',clean=True,
               source=digest(c),build=frozen) for c in 'ABC' for r in (1,2)]
    sources=module(448).sources({c:'subject_'+c for c in 'ABC'},{c:digest(c) for c in 'ABC'})
    assert module(441).runs(rows[::-1],frozen)==sources==[digest(c) for c in 'ABC']
    for k in build:
        reject(module(441).runs,rows,module(440).freeze({**build,k:digest('changed')}))
    log=[dict(action='freeze',case=None,build=frozen)]+[
        dict(action='score',case=r['case'],build=frozen) for r in rows]
    assert module(442).exposures(log,frozen)==list('AABBCC')
    reject(module(442).exposures,[dict(action='develop',case='C',build=frozen)]+log,frozen)
    events=[dict(action=step,process=r['process'],folder=r['folder'])
            for step in ['start','empty','build','reopen','finish'] for r in rows]
    assert module(451).attempts(events)==sorted(r['process'] for r in rows)
    reject(module(451).attempts,events[1:])
    # Separate validators cannot prove that a valid log belongs to these six runs.
    foreign=[dict(e,folder='alt_'+e['folder']) for e in events]
    assert module(451).attempts(foreign)==module(451).attempts(events)
    assert {(e['process'],e['folder']) for e in foreign}!={(r['process'],r['folder']) for r in rows}
    outputs=[]
    bindings=[]
    for c,label in itertools.product('ABC',['left','right','third']):
        pair=[]
        for r in (1,2):
            k=c+str(r)+label
            row=dict(case=c,label=label,repeat=r,mask=digest('mask'+k),mesh=digest('mesh'+k))
            outputs.append(dict(row,overlay=digest('overlay'+k)))
            pair.append(dict(row,build=frozen,source=digest(c),grid=digest('grid'+c),run=digest(c+str(r))))
        expected=digest(json.dumps(pair,sort_keys=True,separators=(',',':')))
        assert module(443).pair(pair[::-1])==expected
        # Changing both roles coherently produces another valid digest.
        swapped=[dict(r,mask=r['mesh'],mesh=r['mask']) for r in pair]
        assert module(443).pair(swapped)!=expected
        bindings.append(dict(case=c,label=label,pair=expected))
    assert module(444).links(bindings,bindings[::-1])
    reject(module(444).links,bindings,[dict(bindings[0],pair=digest('stale'))]+bindings[1:])
    overlays=module(450).outputs(outputs)
    reviews=[dict(overlay=o,state='reviewed') for o in overlays]
    assert module(449).reviews(overlays,reviews)==[]
    reviews[3]['state']='pending'
    assert module(449).reviews(overlays,reviews)==[overlays[3]]
    keys=[r['pair'] for r in bindings]
    results=[dict(pair=k,passed=True) for k in keys]
    assert module(447).join(keys,results,results[::-1])==[]
    for i,k in enumerate(keys):
        mixed=results.copy()
        mixed[i]=dict(pair=k,passed=False)
        assert module(447).join(keys,mixed,results)==[k]
        for n in [1000,10**24]:
            for delta in [-1,0,1]:
                row=dict(pair=k,left=n,right=n,both=999*n//1000+delta,size=2*n)
                assert module(445).overlap(row,k)==(delta>=0)
                reject(module(445).overlap,row,keys[i-1])
        for face,diff in itertools.product(range(6),[-501,-500,500,501]):
            left=[-3000,1000,-2000,4000,0,9000]
            right=left.copy()
            right[face]+=diff
            assert module(446).bounds(dict(pair=k,left=left,right=right),k)==(abs(diff)<=500)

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
