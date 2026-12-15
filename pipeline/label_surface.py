"""Binary ZYX masks to closed, single-shell triangles in RAS mm. No smoothing."""
import numpy as np
from skimage.measure import marching_cubes

def surface(mask, xyz_to_lps):
    if mask.ndim != 3 or mask.dtype != np.bool_ or min(mask.shape)<3 or not mask.any():
        raise ValueError('binary_mask')
    for axis in range(3):
        if mask.take([0,-1],axis=axis).any():
            raise ValueError('touches_boundary')
    a=np.asarray(xyz_to_lps,dtype=float)
    if (a.shape != (4,4) or not np.isfinite(a).all() or
        not np.array_equal(a[3],[0,0,0,1]) or np.linalg.cond(a[:3,:3])>1e6):
        raise ValueError('affine')
    points,faces,_,_=marching_cubes(mask.astype(np.uint8), level=.5,allow_degenerate=False)
    v=(points[:,::-1]@a[:3,:3].T+a[:3,3])*[-1,-1,1]
    # Validate at the precision that will actually appear in the OBJ.
    v=np.round(v,6)
    if not np.isfinite(v).all() or len(np.unique(v,axis=0))!=len(v):
        raise ValueError('vertices')
    edges={}
    parent=list(range(len(faces)))
    def find(i):
        while i!=parent[i]:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    for i,(x,y,z) in enumerate(faces.tolist()):
        for u,w in ((x,y),(y,z),(z,x)):
            if (u,w) in edges:
                raise ValueError('orientation')
            if (w,u) in edges:
                parent[find(i)]=find(edges[w,u])
            edges[u,w]=i
    if any((w,u) not in edges for u,w in edges):
        raise ValueError('open')
    if len({find(i) for i in range(len(faces))})!=1:
        raise ValueError('multiple_shells')
    x,y,z=(v-v.mean(axis=0))[faces].transpose(1,0,2)
    if np.any(np.linalg.norm(np.cross(y-x,z-x),axis=1)==0):
        raise ValueError('degenerate')
    signed6=np.einsum('ij,ij->',x,np.cross(y,z))
    if not np.isfinite(signed6) or signed6==0:
        raise ValueError('volume')
    return v,faces if signed6>0 else faces[:,[0,2,1]]

def export(path,vertices,faces):
    with path.open('x',encoding='ascii',newline='\n') as out:
        for xyz in vertices:
            out.write('v %.6f %.6f %.6f\n'%tuple(xyz))
        for face in faces:
            out.write('f %d %d %d\n'%tuple(face+1))
