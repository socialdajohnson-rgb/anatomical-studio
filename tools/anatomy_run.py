"""Full-anatomy stages: every TotalSegmentator structure plus the body outline, as meshes
and as slice atlases for Blender section planes. Run through tools/run_anatomy.sh.

Usage: anatomy_run.py STAGE RUN_DIR [ENGINE]   STAGE in segment, meshes, atlas

Frames and import are shared with case_run.py (01-import). Rules carried over from the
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

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'pipeline')]
import case_run  # noqa: E402

SIX = ndimage.generate_binary_structure(3, 1)
BODY_HU = -500  # air/tissue boundary for the body outline


def _save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


def body_outline(hu):
    """Largest connected region above -500 HU, holes filled slice by slice (gas, lungs)."""
    mask = hu > BODY_HU
    lab, n = ndimage.label(mask, SIX)
    if n == 0:
        raise ValueError('no body found')
    sizes = np.bincount(lab.ravel())[1:]
    mask = lab == (int(np.argmax(sizes)) + 1)
    for k in range(mask.shape[0]):
        mask[k] = ndimage.binary_fill_holes(mask[k])
    return mask


def stage_segment(run, engine):
    img, info = case_run._scan(run)
    hu = np.asarray(img.dataobj).transpose(2, 1, 0)
    if engine == 'truth':
        truth = np.load(run / '00-source' / 'truth_labels.npz')
        names = list(case_run.LABELS)
        labels = np.zeros(hu.shape, np.uint8)
        for i, name in enumerate(names, 1):
            labels[truth[name]] = i
        table = {i: n for i, n in enumerate(names, 1)}
    elif engine == 'totalseg':
        labels, table = _totalseg_all(img)
    else:
        raise ValueError(engine)
    dest = run / '02-segment'
    dest.mkdir()
    present = {int(i): table[int(i)] for i in np.unique(labels) if i}
    np.save(dest / 'labels.npy', labels)
    np.save(dest / 'body.npy', body_outline(hu))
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


def stage_meshes(run):
    from label_surface import export
    info = case_run._load(run / '01-import' / 'import.json')
    ras = np.array(info['xyz_to_ras'])
    labels = np.load(run / '02-segment' / 'labels.npy')
    table = json.loads((run / '02-segment' / 'labels.json').read_text())['table']
    dest = run / '04-meshes'
    dest.mkdir()
    jobs = [(name, labels == int(i), 1) for i, name in sorted(table.items(), key=lambda kv: int(kv[0]))]
    jobs.append(('body', np.load(run / '02-segment' / 'body.npy'), 2))
    records, failed = [], {}
    for name, mask, step in jobs:
        t = time.monotonic()
        try:
            v, f, flags = mesh_structure(mask, ras, step)
        except ValueError as exc:
            failed[name] = str(exc)
            continue
        path = dest / f'{name}.obj'
        export(path, v, f)
        records.append(dict(object=name, file=path.name, vertices=len(v), faces=len(f), flags=flags,
                            sha256=case_run._sha(path), seconds=round(time.monotonic() - t, 2)))
    _save(dest / 'meshes.json', dict(frame='RAS mm', meshes=records, failed=failed))
    return dict(meshes=len(records), failed=sorted(failed), faces=sum(r['faces'] for r in records))


def _palette(names):
    import anatomy_palette
    return {n: anatomy_palette.colour(n) for n in names}


def stage_atlas(run):
    """Tile every axial slice into one image: CT grey and label colours, for the planes."""
    img, info = case_run._scan(run)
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
    window = np.clip((hu - (50 - 250)) / 500, 0, 1)  # W500 L50: soft tissue and bone edges
    for k in range(Z):
        r, c = divmod(k, cols)
        grey[r * Y:(r + 1) * Y, c * X:(c + 1) * X] = np.round(window[k] * 255)
        tile = lut[labels[k]]
        # Alpha: 255 segmented structure, 128 other tissue inside the body, 0 outside.
        tile[..., 3] = np.where(labels[k] > 0, 255, np.where(body[k], 128, 0))
        colour[r * Y:(r + 1) * Y, c * X:(c + 1) * X] = tile
    dest = run / '05-atlas'
    dest.mkdir()
    np.save(dest / 'ct.npy', grey)
    np.save(dest / 'labels.npy', colour)
    _save(dest / 'atlas.json', dict(cols=cols, rows=rows, tile_xy=[X, Y], slices=Z, window='W500 L50'))
    return dict(cols=cols, rows=rows)


def main():
    stage, run = sys.argv[1], Path(sys.argv[2]).resolve()
    t = time.monotonic()
    if stage == 'segment':
        out = stage_segment(run, sys.argv[3])
    else:
        out = dict(meshes=stage_meshes, atlas=stage_atlas)[stage](run)
    out['seconds'] = round(time.monotonic() - t, 2)
    print(json.dumps({stage: out}, sort_keys=True))


if __name__ == '__main__':
    main()
