"""Independent half-level surface derived from the original array plus the AS-554 edit."""
import hashlib,json,socket,sys,struct
from pathlib import Path
import numpy as np
sys.path.insert(0,'/code')
from label_surface import surface

assert __debug__ and {n for _,n in socket.if_nameindex()}=={'lo'}
record=json.loads(Path('/source.json').read_text())
assert hashlib.sha256(Path('/labels.npy').read_bytes()).hexdigest()==record['mask']
labels=np.load('/labels.npy',allow_pickle=False)
original=labels.copy()
labels[6:9,7:12,19]=1
assert (labels!=original).sum()==15
report={}
for i,name in enumerate(('Step','Wing','Tower'),1):
    v,f=surface(labels==i,record['xyz_to_lps_mm'])
    stl=Path('/out',name+'.stl').read_bytes()
    raw=np.array(list(struct.iter_unpack('<12fH',stl[84:])))[:,3:12].reshape(-1,3,3)
    assert len(raw)==len(f)
    assert set(map(tuple,v))==set(map(tuple,raw.reshape(-1,3).round(9)))
    def volume(t):
        a,b,c=(t-v.mean(axis=0)).transpose(1,0,2)
        return float(np.einsum('ij,ij->',a,np.cross(b,c))/6)
    native,reference=volume(raw),volume(v[f])
    assert reference>0 and abs(reference-abs(native))<1e-8
    old,_=surface(original==i,record['xyz_to_lps_mm'])
    assert (set(map(tuple,v))!=set(map(tuple,old)))==(name=='Step')
    report[name]=reference
Path('/out/reference.json').write_text(json.dumps(report,sort_keys=True)+'\n')
print('PASS | Independent edited surface comparison')
