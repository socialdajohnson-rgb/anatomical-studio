"""Full-anatomy stages: every TotalSegmentator structure plus the body outline, as meshes
and as slice atlases for Blender section planes. Run through tools/run_anatomy.sh.

Usage: anatomy_run.py STAGE RUN_DIR [ENGINE]   STAGE in segment, meshes, interior, atlas

Frames and import are shared with scan_core.py (01-import). Rules carried over from the
pilot: nothing is invented. A structure cut by the scan edge is closed at the edge and
flagged 'clipped'. A structure enclosing a void keeps the void as an inner shell and is
flagged. A structure that cannot be meshed is recorded as failed, never patched.
"""
import json
from pathlib import Path
import sys
import time

import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scan_core  # noqa: E402

SIX = ndimage.generate_binary_structure(3, 1)
BODY_HU = -500  # air/tissue boundary for the body outline


def _save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


BONE_HU = 250  # unlabelled dense tissue: bone the model has no class for (hands, feet, skull parts)
BONE_LABEL = 200  # label index for it; the model's own classes stop at 117
MIN_PART_ML = 30  # separate body parts (a second leg, an arm) at least this large are kept


def body_outline(hu, spacing_xyz):
    """Body regions above -500 HU, holes filled slice by slice (gas, lungs).

    The largest connected region is the body. Further regions are kept when they are at
    least MIN_PART_ML and mostly soft tissue (-200..200 HU), so both legs, both feet or an
    arm held apart from the trunk stay; the scanner table is thin and is not soft tissue.
    """
    mask = hu > BODY_HU
    lab, n = ndimage.label(mask, SIX)
    if n == 0:
        raise ValueError('no body found')
    sizes = np.bincount(lab.ravel())[1:]
    voxel_ml = float(np.prod(spacing_xyz)) / 1000
    soft = np.bincount(lab.ravel(), weights=((hu > -200) & (hu < 200)).ravel())[1:]
    keep = [int(np.argmax(sizes)) + 1]
    keep += [i + 1 for i in range(n) if i + 1 != keep[0] and sizes[i] * voxel_ml >= MIN_PART_ML
             and soft[i] >= .5 * sizes[i]]
    mask = np.isin(lab, keep)
    for k in range(mask.shape[0]):
        mask[k] = ndimage.binary_fill_holes(mask[k])
    return mask


def unlabelled_bone(hu, labels, body, spacing_xyz, min_ml=1.0):
    """Dense tissue (>= BONE_HU) inside the body that no model class covers.

    Labelled structures are dilated by two voxels first, so their own edges and contrast-filled
    vessels or organs the model did name are not repeated. Parts under min_ml are dropped.
    """
    dense = (hu >= BONE_HU) & body & ~ndimage.binary_dilation(labels > 0, SIX, iterations=2)
    dense = ndimage.binary_closing(dense, SIX)
    lab, n = ndimage.label(dense, SIX)
    if n == 0:
        return dense
    sizes = np.bincount(lab.ravel())[1:] * float(np.prod(spacing_xyz)) / 1000
    return np.isin(lab, [i + 1 for i in range(n) if sizes[i] >= min_ml])


def stage_segment(run, engine):
    img, info = scan_core._scan(run)
    hu = np.asarray(img.dataobj).transpose(2, 1, 0)
    if engine == 'truth':
        truth = np.load(run / '00-source' / 'truth_labels.npz')
        names = list(scan_core.LABELS)
        labels = np.zeros(hu.shape, np.uint8)
        for i, name in enumerate(names, 1):
            labels[truth[name]] = i
        table = {i: n for i, n in enumerate(names, 1)}
    elif engine == 'totalseg':
        labels, table = _totalseg_all(img)
    else:
        raise ValueError(engine)
    if labels.shape != hu.shape or not labels.any():
        raise ValueError('empty labels or mismatched scan dimensions')
    dest = run / '02-segment'
    dest.mkdir()
    spacing = info['spacing_xyz']
    body = body_outline(hu, spacing)
    if engine == 'totalseg':
        extra = unlabelled_bone(hu, labels, body, spacing)
        if extra.any():
            labels[extra] = BONE_LABEL
            table = {**table, BONE_LABEL: 'bone_unlabelled'}
    present = {int(i): table[int(i)] for i in np.unique(labels) if i}
    np.save(dest / 'labels.npy', labels)
    np.save(dest / 'body.npy', body)
    _save(dest / 'labels.json', dict(engine=engine, table={str(k): v for k, v in present.items()},
                                     not_found=sorted(set(table.values()) - set(present.values()))))
    return dict(engine=engine, structures=len(present))


def _totalseg_all(img):
    import os
    import torch
    cfg = Path(os.environ['TOTALSEG_HOME_DIR']) / 'config.json'
    cfg.parent.mkdir(exist_ok=True)
    cfg.write_text(json.dumps(dict(send_usage_stats=False, prediction_counter=0, totalseg_id='offline')))
    from totalsegmentator.python_api import totalsegmentator
    from totalsegmentator.map_to_binary import class_map
    allowed = [np.dtype, (np._core.multiarray.scalar, 'numpy.core.multiarray.scalar'),
               np.dtypes.Float64DType, np.dtypes.Float32DType]
    with torch.serialization.safe_globals(allowed):
        out = totalsegmentator(img, output=None, task='total', ml=True, device='cpu', nr_thr_resamp=2,
                               nr_thr_saving=1, quiet=True)
    if out.shape != img.shape or not np.allclose(out.affine, img.affine, atol=1e-4, rtol=0):
        raise ValueError('segmentation frame mismatch')
    if json.loads(cfg.read_text())['send_usage_stats'] is not False:
        raise RuntimeError('usage stats enabled')
    labels = np.asarray(out.dataobj).astype(np.uint8).transpose(2, 1, 0)
    return labels, dict(class_map['total'])


def _shells(mask, xyz_to_lps):
    """Like label_surface.surface but keeps inner shells (voids) instead of refusing them."""
    from skimage.measure import marching_cubes
    a = np.asarray(xyz_to_lps, float)
    points, faces, _, _ = marching_cubes(mask.astype(np.uint8), level=.5, allow_degenerate=False)
    v = np.round((points[:, ::-1] @ a[:3, :3].T + a[:3, 3]) * [-1, -1, 1], 6)
    edges = set()
    for x, y, z in faces.tolist():
        for e in ((x, y), (y, z), (z, x)):
            if e in edges:
                raise ValueError('orientation')
            edges.add(e)
    if any((w, u) not in edges for u, w in edges):
        raise ValueError('open')
    p = v - v.mean(0)
    signed = np.einsum('ij,ij->', p[faces[:, 0]], np.cross(p[faces[:, 1]], p[faces[:, 2]]))
    return v, faces if signed > 0 else faces[:, [0, 2, 1]]


def mesh_structure(mask, ras, step=1):
    """Return (vertices, faces, flags) for one structure, all pieces in one mesh."""
    from label_surface import surface
    from mask_adapter import build
    flags = {}
    if step > 1:
        mask = mask[::step, ::step, ::step]
        ras = ras @ np.diag([step, step, step, 1])
        flags['resolution'] = f'meshed every {step} voxels'
    if any(mask.take([0, -1], axis=a).any() for a in range(3)):
        # Close the surface where the scan ends and say so; the cap is the scan edge.
        mask = np.pad(mask, 1)
        ras = ras @ np.array([[1, 0, 0, -1], [0, 1, 0, -1], [0, 0, 1, -1], [0, 0, 0, 1.]])
        flags['clipped'] = 'cut by the scan edge; closed flat where the scan ends'
    voids = []

    def robust(crop, xyz_to_lps):
        try:
            return surface(crop, xyz_to_lps)
        except ValueError as exc:
            if str(exc) != 'multiple_shells':
                raise
            voids.append(1)
            return _shells(crop, xyz_to_lps)
    pieces = build({'s': (mask, ras)}, robust)['s']
    if voids:
        flags['voids'] = f'{len(voids)} piece(s) enclose a void, kept as inner shells'
    flags['pieces'] = len(pieces)
    offset, vs, fs = 0, [], []
    for v, f in pieces:
        vs.append(v)
        fs.append(f + offset)
        offset += len(v)
    return np.vstack(vs), np.vstack(fs), flags


SMOOTH_MM = 1.2  # Gaussian width for display surfaces: removes voxel steps, keeps form
TAUBIN = (.5, -.53, 12)  # lambda, mu, iterations: smooths slice terracing without shrinking


def taubin(v, f, lam=TAUBIN[0], mu=TAUBIN[1], iterations=TAUBIN[2]):
    """Taubin lambda/mu smoothing on the mesh's own edges (volume-preserving)."""
    from scipy import sparse
    n = len(v)
    i = np.concatenate([f[:, 0], f[:, 1], f[:, 2], f[:, 1], f[:, 2], f[:, 0]])
    j = np.concatenate([f[:, 1], f[:, 2], f[:, 0], f[:, 0], f[:, 1], f[:, 2]])
    adj = sparse.csr_matrix((np.ones(len(i)), (i, j)), shape=(n, n))
    adj.data[:] = 1
    deg = np.asarray(adj.sum(1)).ravel()
    deg[deg == 0] = 1
    avg = sparse.diags(1 / deg) @ adj
    v = v.astype(np.float64)
    for _ in range(iterations):
        v = v + lam * (avg @ v - v)
        v = v + mu * (avg @ v - v)
    return v


THICK_RATIO = 1.6  # slices this much coarser than the in-plane grid get shape-based interpolation
MAX_UPSAMPLE = 6


def shape_upsample(mask, spacing_zyx):
    """Interpolate a mask between thick slices by its in-plane signed distance.

    Each slice's outline becomes a signed distance map in mm (negative inside); maps are blended
    linearly between neighbouring slices and thresholded at zero. Shapes then morph smoothly from
    one slice to the next instead of stacking as terraces. Returns (mask on the finer grid, k),
    where k new slices span one original slice spacing. Original slices are reproduced exactly.
    """
    sz, sy, sx = spacing_zyx
    k = int(min(MAX_UPSAMPLE, max(1, round(sz / max(min(sy, sx), 1.0)))))
    if k < 2:
        return mask, 1
    far = float(max(mask.shape[1] * sy, mask.shape[2] * sx))
    sdf = np.empty(mask.shape, np.float32)
    for z in range(mask.shape[0]):
        m = mask[z]
        if not m.any():
            sdf[z] = far
        elif m.all():
            sdf[z] = -far
        else:
            sdf[z] = (ndimage.distance_transform_edt(~m, sampling=(sy, sx))
                      - ndimage.distance_transform_edt(m, sampling=(sy, sx)))
    n = mask.shape[0]
    pos = np.arange((n - 1) * k + 1) / k
    i0 = np.floor(pos).astype(int)
    i1 = np.minimum(i0 + 1, n - 1)
    t = (pos - i0).astype(np.float32)[:, None, None]
    up = sdf[i0] * (1 - t) + sdf[i1] * t
    # A zero-distance boundary pixel is outside in the slice itself; keep the same rule.
    return up < 0, k


def smooth_surfaces(mask, ras, step=1, sigma_mm=SMOOTH_MM):
    """Display surfaces from the lightly blurred mask (iso 0.5), full and browser detail.

    The raw voxel mesh stays the reference. Blur width is set in millimetres per axis,
    at least 0.8 voxel, so anisotropic slices smooth evenly. Thin parts that would vanish
    are retried with a narrower blur. Remaining slice terracing is removed with Taubin
    smoothing, which does not shrink the surface. Returns {'display': (v, f), 'web': (v, f)} in RAS mm.
    """
    from skimage.measure import marching_cubes
    if step > 1:
        mask = mask[::step, ::step, ::step]
        ras = ras @ np.diag([step, step, step, 1])
    spacing_zyx = np.linalg.norm(ras[:3, :3], axis=0)[::-1]
    box = ndimage.find_objects(mask.astype(np.uint8))[0]
    k = 1
    for scale in (1, .6, .35):
        sigma = np.maximum(sigma_mm * scale / spacing_zyx, .8 * scale)
        pad = int(np.ceil(3 * sigma.max())) + 2
        lo = [b.start - pad for b in box]
        crop = np.pad(mask, pad)[tuple(slice(b.start, b.stop + 2 * pad) for b in box)]
        if spacing_zyx[0] > THICK_RATIO * min(spacing_zyx[1:]):
            # Thick slices: morph the outline between slices, then blur evenly in mm.
            crop, k = shape_upsample(crop, spacing_zyx)
            fine = spacing_zyx / [k, 1, 1]
            sigma = np.maximum(sigma_mm * scale / fine, .8 * scale)
        field = ndimage.gaussian_filter(crop.astype(np.float32), sigma)
        if field.max() > .55:
            break
    out = {}
    for key, size in (('display', 1), ('web', 2)):
        try:
            v, f, _, _ = marching_cubes(field, .5, step_size=size, allow_degenerate=False)
        except (RuntimeError, ValueError):
            v, f, _, _ = marching_cubes(field, .5, step_size=1, allow_degenerate=False)
        if size == 2 and len(f) < 200:  # tiny structures keep full detail in the browser
            v, f, _, _ = marching_cubes(field, .5, step_size=1, allow_degenerate=False)
        v = taubin(v, f)
        v[:, 0] /= k  # back to original slice index units
        xyz = (v + lo)[:, ::-1]
        w = xyz @ ras[:3, :3].T + ras[:3, 3]
        a, b, c = w[f].transpose(1, 0, 2)
        if np.einsum('ij,ij->', a - w.mean(0), np.cross(b - w.mean(0), c - w.mean(0))) < 0:
            f = f[:, [0, 2, 1]]
        out[key] = (w, f.astype(np.uint32))
    return out


def _write_smooth(run, name, mask, ras, step=1):
    from label_surface import export
    surf = smooth_surfaces(mask, ras, step, 3.0 if name == 'body' else SMOOTH_MM)
    (run / '04-meshes' / 'smooth').mkdir(exist_ok=True)
    (run / '04-meshes' / 'web').mkdir(exist_ok=True)
    v, f = surf['display']
    export(run / '04-meshes' / 'smooth' / f'{name}.obj', v, f.astype(np.int64))
    wv, wf = surf['web']
    np.savez(run / '04-meshes' / 'web' / f'{name}.npz', v=wv.astype(np.float32), f=wf)
    return dict(smooth_file=f'smooth/{name}.obj', smooth_faces=len(f), web_file=f'web/{name}.npz',
                web_faces=len(wf))


def stage_meshes(run):
    from label_surface import export
    info = scan_core._load(run / '01-import' / 'import.json')
    ras = np.array(info['xyz_to_ras'])
    labels = np.load(run / '02-segment' / 'labels.npy')
    table = json.loads((run / '02-segment' / 'labels.json').read_text())['table']
    dest = run / '04-meshes'
    dest.mkdir()
    def jobs():  # one full-size mask in memory at a time
        for i, name in sorted(table.items(), key=lambda kv: int(kv[0])):
            yield name, labels == int(i), 1
        yield 'body', np.load(run / '02-segment' / 'body.npy'), 2
    records, failed = [], {}
    for name, mask, step in jobs():
        t = time.monotonic()
        try:
            v, f, flags = mesh_structure(mask, ras, step)
        except ValueError as exc:
            failed[name] = str(exc)
            continue
        path = dest / f'{name}.obj'
        export(path, v, f)
        records.append(dict(object=name, file=path.name, vertices=len(v), faces=len(f), flags=flags,
                            sha256=scan_core._sha(path), **_write_smooth(run, name, mask, ras, step),
                            seconds=round(time.monotonic() - t, 2)))
    _save(dest / 'meshes.json', dict(frame='RAS mm', meshes=records, failed=failed))
    return dict(meshes=len(records), failed=sorted(failed), faces=sum(r['faces'] for r in records))


SOFT = ('liver', 'spleen', 'pancreas', 'kidney_left', 'kidney_right', 'adrenal_gland_left', 'adrenal_gland_right',
        'stomach', 'duodenum', 'small_bowel', 'colon', 'esophagus', 'gallbladder', 'urinary_bladder', 'heart',
        'prostate', 'thyroid_gland')
MIN_DETAIL_VOXELS = 20  # smaller specks are image noise at this scale, not shown


def interior_masks(hu, organ):
    """Intensity-defined detail inside one organ outline; never outside it.

    The organ is eroded by two voxels so its blurred boundary does not read as detail, and
    the CT is lightly smoothed (Gaussian, 0.7 voxel) against noise. Soft organs: 'bright'
    is at least max(40 HU, 3 robust SD) above the organ median, 'dark' at least max(60 HU,
    3 robust SD) below. Lungs: 'dense' is at least -500 HU. Names describe intensity only.
    """
    box = ndimage.find_objects(organ.astype(np.uint8))[0]
    box = tuple(slice(max(b.start - 2, 0), b.stop + 2) for b in box)
    core = ndimage.binary_erosion(organ[box], SIX, iterations=2)
    if core.sum() < 200:
        return []
    smooth = ndimage.gaussian_filter(hu[box].astype(np.float32), .7)
    values = smooth[core]
    median = float(np.median(values))
    spread = 1.4826 * float(np.median(np.abs(values - median)))
    return median, spread, box, core, smooth


def detail_layers(hu, organ, name):
    found = interior_masks(hu, organ)
    if not found:
        return []
    median, spread, box, core, smooth = found
    if name.startswith('lung'):
        rules = [('dense', smooth >= -500, '>= -500 HU')]
    elif name in SOFT:
        hi, lo = median + max(40, 3 * spread), median - max(60, 3 * spread)
        rules = [('bright', smooth >= hi, f'>= {hi:.0f} HU (organ median + max(40, 3 SD))'),
                 ('dark', smooth <= lo, f'<= {lo:.0f} HU (organ median - max(60, 3 SD))')]
    else:
        return []
    layers = []
    for kind, hit, rule in rules:
        m = core & hit
        lab, n = ndimage.label(m, SIX)
        if n:
            sizes = np.bincount(lab.ravel())
            keep = sizes >= MIN_DETAIL_VOXELS
            keep[0] = False
            m = keep[lab]
        if m.any():
            full = np.zeros(hu.shape, bool)
            full[box] = m
            layers.append((kind, full, rule))
    return layers


def stage_interior(run):
    """Mesh the detail layers of every soft organ and lung lobe found."""
    from label_surface import export
    img, info = scan_core._scan(run)
    hu = np.asarray(img.dataobj, np.float32).transpose(2, 1, 0)
    ras = np.array(info['xyz_to_ras'])
    labels = np.load(run / '02-segment' / 'labels.npy')
    table = json.loads((run / '02-segment' / 'labels.json').read_text())['table']
    dest = run / '04-meshes' / 'interior'
    dest.mkdir()
    records, failed = [], {}
    for i, name in sorted(table.items(), key=lambda kv: int(kv[0])):
        for kind, mask, rule in detail_layers(hu, labels == int(i), name):
            obj = f'{name}__{kind}'
            try:
                v, f, flags = mesh_structure(mask, ras)
            except ValueError as exc:
                failed[obj] = str(exc)
                continue
            flags['rule'] = rule
            path = dest / f'{obj}.obj'
            export(path, v, f)
            records.append(dict(object=obj, parent=name, kind=kind, file=f'interior/{path.name}',
                                vertices=len(v), faces=len(f), flags=flags, sha256=scan_core._sha(path),
                                **_write_smooth(run, obj, mask, ras)))
    _save(run / '04-meshes' / 'interior.json', dict(meshes=records, failed=failed))
    return dict(layers=len(records), failed=sorted(failed))


def _palette(names):
    import anatomy_palette
    return {n: anatomy_palette.colour(n) for n in names}


HU_CODING = 'byte = clip((HU + 1024) / 8, 0, 255); HU = byte * 8 - 1024'


def hu_code(hu):
    return np.clip(np.round((hu + 1024) / 8), 0, 255).astype(np.uint8)


def stage_atlas(run):
    """Tile every axial slice into one image: CT grey and label colours, for the planes."""
    img, info = scan_core._scan(run)
    hu = np.asarray(img.dataobj, np.float32).transpose(2, 1, 0)
    labels = np.load(run / '02-segment' / 'labels.npy')
    body = np.load(run / '02-segment' / 'body.npy')
    table = json.loads((run / '02-segment' / 'labels.json').read_text())['table']
    Z, Y, X = hu.shape
    cols = int(np.ceil(np.sqrt(Z)))
    rows = int(np.ceil(Z / cols))
    if max(cols * X, rows * Y) > 16384:
        raise ValueError('atlas too large; add in-plane downsampling')
    grey = np.zeros((rows * Y, cols * X), np.uint8)
    colour = np.zeros((rows * Y, cols * X, 4), np.uint8)
    lut = np.zeros((256, 4), np.uint8)
    for i, name in table.items():
        lut[int(i)] = [round(255 * c) for c in _palette([name])[name]] + [255]
    code = hu_code(hu)
    for k in range(Z):
        r, c = divmod(k, cols)
        grey[r * Y:(r + 1) * Y, c * X:(c + 1) * X] = code[k]
        tile = lut[labels[k]]
        # Alpha: 255 segmented structure, 128 other tissue inside the body, 0 outside.
        tile[..., 3] = np.where(labels[k] > 0, 255, np.where(body[k], 128, 0))
        colour[r * Y:(r + 1) * Y, c * X:(c + 1) * X] = tile
    dest = run / '05-atlas'
    dest.mkdir()
    np.save(dest / 'ct.npy', grey)
    np.save(dest / 'labels.npy', colour)
    _save(dest / 'atlas.json', dict(cols=cols, rows=rows, tile_xy=[X, Y], slices=Z, coding=HU_CODING))
    return dict(cols=cols, rows=rows)


def main():
    stage, run = sys.argv[1], Path(sys.argv[2]).resolve()
    t = time.monotonic()
    if stage == 'segment':
        out = stage_segment(run, sys.argv[3])
    else:
        out = dict(meshes=stage_meshes, interior=stage_interior, atlas=stage_atlas)[stage](run)
    out['seconds'] = round(time.monotonic() - t, 2)
    print(json.dumps({stage: out}, sort_keys=True))


if __name__ == '__main__':
    main()
