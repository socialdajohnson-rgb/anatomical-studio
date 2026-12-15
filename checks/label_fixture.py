"""Asymmetric synthetic calibration with rotated axes and descending depth."""
import hashlib,json,socket,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,'/code')
from label_surface import surface,export

assert __debug__ and {n for _,n in socket.if_nameindex()}=={'lo'}
root=Path('/out')
labels=np.zeros((30,44,50),dtype=np.uint8)
labels[2:9,3:12,4:14]=1
labels[6:9,7:12,14:19]=1
labels[12:23,25:38,9:16]=2
labels[16:21,20:25,11:16]=2
labels[7:16,14:23,31:45]=3
labels[16:20,17:22,34:38]=3
affine=np.array([[0,-1.25,0,23],[.75,0,0,-16],[0,0,-2,31],[0,0,0,1]])
np.save(root/'labels.npy',labels,allow_pickle=False)
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
report=dict(xyz_to_lps_mm=affine.tolist(),frame='RAS mm',mask=digest(root/'labels.npy'),parts={})
for i,name in enumerate(['Step','Wing','Tower'],1):
    mask=labels==i
    v,f=surface(mask,affine)
    path=root/(name+'.obj')
    export(path,v,f)
    report['parts'][name]=dict(label=i,vertices=len(v),triangles=len(f),obj=digest(path))
    reflected=affine.copy()
    reflected[0]*=-1
    rv,rf=surface(mask,reflected)
    assert np.array_equal(rv,v*[-1,1,1]) and np.array_equal(rf,f[:,[0,2,1]])
for m,a,reason in [(labels,affine,'binary_mask'),(labels==0,affine,'touches_boundary'),
                   (labels==4,affine,'binary_mask'),(labels==1,np.zeros((4,4)),'affine'),
                   (labels>0,affine,'multiple_shells')]:
    try:
        surface(m,a)
    except ValueError as exc:
        assert exc.args==(reason,)
    else:
        raise AssertionError(reason)
(root/'source.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
