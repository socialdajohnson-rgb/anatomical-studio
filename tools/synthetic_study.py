"""Offline synthetic DICOM calibration. No input files, real anatomy or model calls."""
from io import BytesIO
from itertools import permutations, product
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, ImplicitVRLittleEndian

sys.path.insert(0, str(Path(__file__).resolve().parent))
import local_planes as reader
from series_gate import gate
from voxel_frame import make_affine, to_scene, from_scene
from mask_overlap import compare_masks

SHAPE = (112, 88, 280)  # planes, rows, columns
ORIGIN = (111.6, 39.15, -10)
STEP = (0.8, 0.9, 1.0)
NAMES = ('Orbit', 'Helix', 'Bloom')


def field(i, x, y, z):
    """Positive inside. Distances in a synthetic right-handed millimetre frame."""
    if i == 0:
        u, v, w = x+69, y+4, z-34
        a, b = .96*u + .28*v, -.28*u + .96*v
        k, h = .8*b + .6*w, -.6*b + .8*w
        angle = np.arctan2(h, a)
        ring = 21 + 1.9*np.cos(3*angle+.3)
        tube = 8.3 + 2*np.sin(2*angle+.4)
        return tube - np.hypot(np.hypot(a, h)-ring, k)
    if i == 1:
        u, v, w = x-3*np.sin(z*.066), y-7, z-42
        angle = np.arctan2(v,u) - .036*w
        # Rounded flutes, fading towards the tips.
        flute = .145*np.cos(7*angle)*np.clip(1-(w/39)**4, 0, 1)
        radius = 22*(1 + .095*np.sin(.113*w) + flute)
        return 22*(1 - ((np.hypot(u,v)/radius)**3.2 + abs(w/39)**3.2)**(1/3.2))
    u, v, w = x-69, y+5, z-30
    p, q = .8*u-.6*w, .6*u+.8*w
    t = np.arctan2(v,p) + .012*q
    r = np.hypot(p,v)
    rib = 1 + .105*np.cos(10*t)*np.minimum(1, (r/14)**2)
    return 26*(1 - np.hypot(r/(28*rib), q/23))


def scan():
    z,y,x = np.ogrid[0:SHAPE[0],0:SHAPE[1],0:SHAPE[2]]
    x,y,z = ORIGIN[0]-STEP[0]*x, ORIGIN[1]-STEP[1]*y, ORIGIN[2]+STEP[2]*z
    signal = np.full(SHAPE, -64.)
    truth = []
    for i in range(3):
        f = field(i,x,y,z)
        truth.append(f>0)
        np.maximum(signal, f, out=signal)
    # Half-integer threshold avoids intersections exactly at lattice vertices.
    return np.ceil(signal*256).astype('<i2'), truth


def encode(i, pixels, syntax):
    d = Dataset()
    d.file_meta = FileMetaDataset()
    d.file_meta.TransferSyntaxUID = syntax
    d.SOPClassUID = CTImageStorage
    d.SOPInstanceUID = f'2.25.{170000+i}'
    d.SeriesInstanceUID = '2.25.160000'
    d.FrameOfReferenceUID = '2.25.150000'
    d.Modality, d.PatientAge = 'CT', '040Y'  # fictitious gate fixture
    d.ImagePositionPatient = [-ORIGIN[0], -ORIGIN[1], float(ORIGIN[2]+i*STEP[2])]
    d.ImageOrientationPatient = [1,0,0,0,1,0]
    d.PixelSpacing, d.SliceThickness = [STEP[1],STEP[0]], STEP[2]
    d.Rows, d.Columns = pixels.shape
    d.SamplesPerPixel, d.PhotometricInterpretation = 1, 'MONOCHROME2'
    d.BitsAllocated = d.BitsStored = 16
    d.HighBit, d.PixelRepresentation = 15, 1
    d.RescaleSlope, d.RescaleIntercept = .5, -.25
    d.PixelData = pixels.tobytes()
    buf = BytesIO()
    reader.pydicom.dcmwrite(buf,d,enforce_file_format=True)
    return buf.getvalue()


def decode(raw):
    headers = [reader.source.header(b) for b in raw]
    verdict = gate(headers, SHAPE[0])
    if not verdict['ok']:
        raise ValueError(verdict['reasons'])
    order, _, _, spacing = reader.geometry(headers)
    first = headers[order[0]]
    affine = make_affine(first['ImageOrientationPatient'], first['ImagePositionPatient'],
                         first['PixelSpacing'], spacing[0])
    return np.stack([reader.plane(raw[i], headers[i]) for i in order]), affine


def surface(signal, affine):
    """Six conforming tetrahedra per boundary cube, shared crossing IDs, outward winding."""
    inside = signal > 0
    for axis in range(3):
        if inside.take([0,-1], axis=axis).any():
            raise ValueError('cropped foreground')
    count = np.zeros(np.subtract(signal.shape,1), np.uint8)
    for corner in product((0,1),repeat=3):
        count += inside[tuple(slice(c, c+n) for c,n in zip(corner,count.shape))]
    start = np.ravel_multi_index(np.nonzero((count>0)&(count<8)),signal.shape)
    stride = np.asarray([signal.shape[1]*signal.shape[2],signal.shape[2],1])
    s = signal.ravel()
    pieces, outward = [], []
    for axes in permutations(range(3)):
        offsets = np.cumsum([0,*stride[list(axes)]])
        tetra = start[:,None] + offsets
        pattern = (s[tetra]>0) @ np.array([1,2,4,8])
        corners = np.vstack((np.zeros(3),np.eye(3)[list(axes)].cumsum(axis=0)))
        for tag in range(1,15):
            t = tetra[pattern==tag]
            if not len(t):
                continue
            a,b = [[j for j in range(4) if bool(tag & (1<<j)) == k] for k in (True,False)]
            pairs = list(product(a,b))
            if len(pairs)==4:
                pairs[2],pairs[3] = pairs[3],pairs[2]
            for tri in ([0,1,2],[0,2,3]) if len(pairs)==4 else ([0,1,2],):
                pieces.append(t[:,np.asarray(pairs)[tri]])
                outward.append(np.broadcast_to(corners[b[0]]-corners[a[0]], (len(t),3)))
    edges = np.sort(np.concatenate(pieces).reshape(-1,2),axis=1)
    keys, inverse = np.unique(edges[:,0]*s.size + edges[:,1], return_inverse=True)
    lo,hi = np.divmod(keys,s.size)
    a,b = [np.array(np.unravel_index(ix, signal.shape)).T.astype(float) for ix in (lo,hi)]
    p = a + (b-a)*(s[lo].astype(float)/(s[lo].astype(float)-s[hi]))[:,None]
    faces = inverse.reshape(-1,3).astype(np.int32)
    v0,v1,v2 = p[faces].transpose(1,0,2)
    normal = np.cross(v1-v0,v2-v0)
    sign = np.einsum('ij,ij->i',normal,np.concatenate(outward))
    if np.any(sign==0):
        raise ValueError('degenerate face')
    # z,y,x -> x,y,z is an odd permutation. LPS -> RAS flips two axes.
    faces[sign>0] = faces[sign>0,::-1]
    idx = p[:,::-1]
    m = np.array(affine)
    world = (idx @ m[:3,:3].T + m[:3,3]) * [-.001,-.001,.001]
    expected = idx * [-.8,-.9,1.] + [111.6,39.15,-10]
    np.testing.assert_allclose(world*1000,expected,rtol=0,atol=1e-9)
    for xyz, point in zip(idx[::5000],world[::5000]):
        np.testing.assert_allclose(to_scene(affine,xyz.tolist()),point,rtol=0,atol=1e-10)
        np.testing.assert_allclose(from_scene(affine,point.tolist()),xyz,rtol=0,atol=1e-9)
    # Estimate normals from decoded samples for shading only. Account for both
    # axis flips and the positive-inside convention. Never move a vertex.
    fraction = ((p-a)*(b-a)).sum(1)/np.square(b-a).sum(1)
    gradient = []
    for axis, delta in ((2,.8),(1,.9),(0,-1.)):
        g = np.gradient(signal,delta,axis=axis).ravel()
        gradient.append(g[lo]*(1-fraction)+g[hi]*fraction)
    normals = np.stack(gradient,axis=1)
    norms = np.linalg.norm(normals,axis=1)
    if not np.isfinite(norms).all() or norms.min()<=0:
        raise ValueError('invalid shading normal')
    return world, faces, normals/norms[:,None]


def chunks(mask):
    for plane in mask:
        yield plane.tobytes()


def build(out):
    pixels, truth = scan()
    raw = [encode(i, p, ExplicitVRLittleEndian) for i,p in enumerate(pixels)]
    for broken in [raw[1:],raw[:-1]+raw[:1]]:
        try:
            decode(broken)
        except ValueError:
            continue
        raise AssertionError('invalid series accepted')
    np.random.default_rng(233).shuffle(raw)
    volume, affine = decode(raw)
    repeat, other = decode([encode(i,pixels[i],ImplicitVRLittleEndian)
                            for i in reversed(range(len(pixels)))])
    np.testing.assert_array_equal(volume,pixels.astype(float)*.5-.25)
    np.testing.assert_array_equal(volume,repeat)
    grid = dict(shape=list(volume.shape),affine=affine)
    report = dict(slices=len(volume),samples=volume.size,shapes={})
    arrays = {}
    x = ORIGIN[0]-STEP[0]*np.arange(volume.shape[2])
    for i,window in enumerate((x < -35, abs(x)<=35, x > 35)):
        mask = (volume>0)&window
        result = compare_masks(chunks(mask),chunks(truth[i]),grid,dict(grid,affine=other))
        if not result['passed'] or result['dice'] != 1.0:
            raise ValueError('label mismatch')
        points, faces, normals = surface(np.where(window,volume,-8192.),affine)
        residual = float(np.max(np.abs(field(i,*(points.T*1000)))))
        if residual > .5:
            raise ValueError(('surface field residual',i,residual))
        name=NAMES[i]
        arrays[name+'_normals'] = normals.astype(np.float32)
        arrays[name],arrays[name+'_tri'] = points,faces
        report['shapes'][name] = dict(vertices=len(points),triangles=len(faces),
            foreground=int(mask.sum()),dice=result['dice'],max_abs_field=residual,
            sha256=hashlib.sha256(points.tobytes()+faces.tobytes()).hexdigest())
    np.savez(out/'geometry.npz',**arrays)
    (out/'study.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__ == '__main__':
    dest = Path(sys.argv[1]).resolve()
    if not dest.is_dir() or any(dest.iterdir()):
        raise ValueError('empty output directory required')
    build(dest)
