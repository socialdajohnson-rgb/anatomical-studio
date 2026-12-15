"""Isolated synthetic mesh and OBJ test bench. Run via replay477.sh."""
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

targets={i:[] for i in range(404,416)}
targets.update({i:[i-12] for i in range(416,428)})
targets[428]=[404,405]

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
    import math
    verts=[[0,0,0],[2,0,0],[0,3,0],[0,0,5]]
    faces=[[0,2,1],[0,1,3],[0,3,2],[1,2,3]]
    assert module(404).fans(4,faces)==[]
    assert module(405).islands(4,faces)==[[0,1,2,3]]
    assert module(406).loops(4,faces)==[]
    assert module(406).loops(4,faces[:-1])==[[1,3,2]]
    assert module(408).euler(4,faces)==2
    assert module(408).euler(4,faces[:-1])==1
    # Two closed tetrahedra touching at a single vertex.
    joined=faces+[[i+3 if i else 0 for i in f] for f in faces]
    assert module(404).fans(7,joined)==[0]
    assert module(405).islands(7,joined)==[list(range(4)),list(range(4,8))]
    assert module(408).euler(7,joined)==3
    assert module(409).coincident(verts+[[-0.0,0,0],verts[3]])==[[0,4],[3,5]]
    for changes in itertools.product([False,True], repeat=4):
        flipped=[f[::-1] if flag else f[:] for f,flag in zip(faces,changes)]
        assert module(407).flips(4,flipped)==[i for i,b in enumerate(changes) if b!=changes[0]]
        if not changes[0] and any(changes):
            reject(module(406).loops,4,flipped)
    tri=[[0,1,2]]
    assert math.isclose(module(410).quality(verts,tri)[0],12*math.sqrt(3)/26)
    assert module(411).normals(verts,tri)==[[0,0,1]]*3+[None]
    thin=[[0,0,0],[1,0,0],[1,1e-15,0]]
    assert module(410).quality(thin,tri)[0]>0
    assert module(411).normals(thin,tri)==[[0,0,1]]*3
    for i in (410,411):
        reject(getattr(module(i),'quality' if i==410 else 'normals'),[[10**500,0,0],*verts[1:]],tri)
    for axes in itertools.permutations([1,2,3]):
        for signs in itertools.product([-1,1],repeat=3):
            signed=[a*s for a,s in zip(axes,signs)]
            v,f=module(412).remap(verts,faces,signed)
            assert v==[[p[a-1]*s for a,s in zip(axes,signs)] for p in verts]
            # Origin plus three axis intercepts. Last outward face must enclose +5 cubic units.
            a,b,c=[v[j] for j in f[-1]]
            det=sum(a[j]*(b[(j+1)%3]*c[(j+2)%3]-b[(j+2)%3]*c[(j+1)%3]) for j in range(3))
            assert det==30
            data=module(414).encode(v,f)
            assert data.isascii() and data.endswith('\n') and '-0.000000' not in data
            parsed=module(413).parse(data)
            assert parsed==[v,f] and module(415).compare(v,f,*parsed)
            assert not module(415).compare(v,f,v,[f[0][::-1],*f[1:]])
    for order in itertools.permutations(range(4)):
        shuffled=[verts[i] for i in order]
        fs=[[order.index(j) for j in t[1:]+t[:1]] for t in faces[::-1]]
        assert module(415).compare(verts,faces,shuffled,fs)
    reject(module(414).encode,[[0,0,0],[0,1e-8,0],[1,0,0]],tri)
    for suffix in ['f 1 2 01\n','f 1 2 3','f 1 2 3\r\n','f 1/1 2 3\n','f 1 2 3\nf 3 2 1\n']:
        reject(module(413).parse,'v 0 0 0\nv 1 0 0\nv 0 1 0\n'+suffix)

independent()
def calibration():
    from pathlib import Path
    for name,center,dims in [('Left',(-41,7,18),(12,10,8)),('Right',(29,-11,3),(6,8,10)),
                             ('Top',(4,19,57),(8,12,14))]:
        raw=Path('/src',name+'.obj').read_text(encoding='ascii')
        reject(module(413).parse,raw)
        lines=raw.splitlines()
        assert len(lines)==16 and lines[1]=='o '+name
        vertices=[list(map(float,row.split()[1:])) for row in lines[2:10]]
        corners=[(m-d/2,m+d/2) for m,d in zip(center,dims)]
        assert set(map(tuple,vertices))==set(itertools.product(*corners))
        triangles=[]
        for line in lines[10:]:
            tag,*indices=line.split()
            assert tag=='f' and len(set(indices))==4
            a,b,c,d=[int(k)-1 for k in indices]
            triangles.extend([[a,b,c],[a,c,d]])
        assert module(404).fans(8,triangles)==[]
        assert module(405).islands(8,triangles)==[list(range(12))]
        assert module(406).loops(8,triangles)==[]
        assert module(407).flips(8,triangles)==[]
        assert module(408).euler(8,triangles)==2
        volume6=0
        for face in triangles:
            a,b,c=[vertices[k] for k in face]
            volume6+=sum(a[i]*(b[(i+1)%3]*c[(i+2)%3]-b[(i+2)%3]*c[(i+1)%3]) for i in range(3))
        assert volume6==6*dims[0]*dims[1]*dims[2]
        assert module(413).parse(module(414).encode(vertices,triangles))==[vertices,triangles]

calibration()
out={}
for i,deps in targets.items():
    try:
        n,issues=exercise(i)
        out[i]=dict(checks=n,failures=len(issues),examples=issues[:3],
                    insensitive=[j for j in deps if not exercise(i,j)[1]] if not issues else [])
    except Exception as exc:
        out[i]=dict(error=type(exc).__name__)
print(json.dumps(out))
