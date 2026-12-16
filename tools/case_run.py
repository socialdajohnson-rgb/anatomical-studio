"""Per-case pipeline stages: DICOM series -> scan -> labels -> Slicer masks -> raw meshes.

Run through tools/run_case.sh, which gives every stage a fresh, network-isolated process.
Usage: case_run.py STAGE RUN_DIR [ENGINE]. Each stage reads the previous stage's folder
and writes only its own. Nothing here prints scan values, identifiers or paths.

Frames: the importer builds the DICOM voxel XYZ (column, row, slice) -> LPS mm affine.
The scan array and the label NIfTI carry the RAS form; scan.nrrd beside the masks is LPS. The .seg.nrrd stores LPS, as
Slicer does. Meshes are built from the reopened .seg.nrrd, so a mask edited in Slicer
flows into the meshes on the next run of the 'meshes' stage.
"""
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'pipeline')]
LABELS = ('kidney_left', 'kidney_right', 'spleen')
COLOURS = {'kidney_left': '0.80 0.42 0.32', 'kidney_right': '0.86 0.55 0.36', 'spleen': '0.55 0.24 0.38'}
FLIP = np.diag([-1.0, -1.0, 1.0, 1.0])  # LPS <-> RAS, its own inverse


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


def _load(path):
    return json.loads(path.read_text())


def stage_source(run):
    """Synthetic cases only: fabricate the DICOM series and its independent expectations."""
    import synthetic_abdomen
    dest = run / '00-source'
    (dest / 'dicom').mkdir(parents=True)
    count = synthetic_abdomen.write_case(dest)
    return dict(slices=count)


def stage_import(run):
    import first_series
    import local_planes
    from series_gate import gate
    from voxel_frame import make_affine
    case = run.name.split('.')[1]
    if case == 'A1':
        raw, headers, manifest = _a1_series()
    elif case in ('B1', 'T1', 'H1', 'R1', 'P1', 'P2', 'L1', 'U1'):
        import fetch_series  # verified private copy: per-object hashes, listing, identity, geometry
        raw, headers, manifest, _ = fetch_series.series(case)
    else:
        files = sorted((run / '00-source' / 'dicom').glob('*.dcm'))
        raw = [f.read_bytes() for f in files]
        headers = [first_series.header(b) for b in raw]
        verdict = gate(headers, len(headers))
        if not verdict['ok']:
            raise ValueError(f"series gate: {verdict['reasons']}")
        manifest = hashlib.sha256(''.join(_sha(f) + '\n' for f in files).encode()).hexdigest()
    order, _, _, _ = local_planes.geometry(headers)
    iop = np.asarray(headers[0]['ImageOrientationPatient'], float)
    normal = np.cross(iop[:3], iop[3:])
    along = np.array([np.dot(headers[i]['ImagePositionPatient'], normal) for i in order])
    step = float(np.median(np.diff(along)))
    first = headers[order[0]]
    lps = np.array(make_affine(first['ImageOrientationPatient'], first['ImagePositionPatient'],
                               first['PixelSpacing'], step))
    volume = np.stack([local_planes.plane(raw[i], headers[i]) for i in order])  # Z, Y, X
    dest = run / '01-import'
    dest.mkdir()
    np.save(dest / 'scan.npy', volume)  # runs in the metadata env, which has no NIfTI writer
    info = dict(slices=len(raw), shape_zyx=list(volume.shape), xyz_to_lps=lps.tolist(),
                xyz_to_ras=(FLIP @ lps).tolist(), spacing_xyz=np.linalg.norm(lps[:3, :3], axis=0).tolist(),
                source_manifest_sha256=manifest)
    _save(dest / 'import.json', info)
    return dict(slices=len(raw), shape_zyx=info['shape_zyx'])


def _a1_series():
    """Public case A1 from its verified local copy (AS-161): no transfer, no file copies.

    readback() checks every object's SHA-256 and MD5 against the pinned listing and the
    container digest. check_ab_headers() applies the A-slot identity and geometry gate,
    with the documented waiver for this cohort's absent age field only.
    """
    import first_series as fs
    from pilot_preflight import check_ab_headers
    inventory = json.loads(fs.HASHES.read_bytes())
    with fs.BLOB.open('rb') as stream:
        headers = fs.readback(fs.first_manifest(), inventory, stream)
        check_ab_headers('A', [], headers)
        raw = []
        for item in inventory['objects']:
            stream.seek(item['offset'])
            data = stream.read(item['size'])
            if hashlib.sha256(data).hexdigest() != item['sha256']:
                raise ValueError('A1 object changed')
            raw.append(data)
    return raw, headers, inventory['sha256']


def _scan(run):
    import nibabel as nib
    info = _load(run / '01-import' / 'import.json')
    volume = np.load(run / '01-import' / 'scan.npy')
    if list(volume.shape) != info['shape_zyx']:
        raise ValueError('scan grid changed after import')
    return nib.Nifti1Image(volume.transpose(2, 1, 0), np.array(info['xyz_to_ras'])), info


def stage_segment(run, engine, partial=False):
    import nibabel as nib
    img, info = _scan(run)
    shape = tuple(info['shape_zyx'])
    if engine == 'truth':
        # Synthetic stand-in for model output: the generator's own voxel labels.
        truth = np.load(run / '00-source' / 'truth_labels.npz')
        masks = {k: truth[k] for k in LABELS}
    elif engine == 'totalseg':
        masks = _totalseg(img)
    else:
        raise ValueError(f'unknown engine {engine}')
    labels = np.zeros(shape, np.uint8)
    counts = {}
    for value, name in enumerate(LABELS, 1):
        mask = masks[name]
        if mask.shape != shape:
            raise ValueError(f'{name}: label grid differs from scan grid')
        if (labels[mask] != 0).any():
            raise ValueError(f'{name}: overlaps another label')
        labels[mask] = value
        counts[name] = int(mask.sum())
    dest = run / '02-segment'
    dest.mkdir()
    nib.save(nib.Nifti1Image(labels.transpose(2, 1, 0), img.affine), dest / 'labels.nii.gz')
    empty = [k for k, n in counts.items() if n == 0]
    _save(dest / 'segment.json', dict(engine=engine, labels=list(LABELS), voxels=counts, missing=empty))
    if empty and not partial:
        raise ValueError(f'empty segmentation for {empty}')
    if len(empty) == len(LABELS):
        raise ValueError('nothing segmented')
    return dict(engine=engine, voxels=counts)


def _totalseg(img):
    """TotalSegmentator 'total' task, CPU, offline weights; see checks/seg_synthetic.py."""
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
        out = totalsegmentator(img, output=None, task='total', ml=True, device='cpu', nr_thr_resamp=1,
                               nr_thr_saving=1, quiet=True, roi_subset=list(LABELS))
    if json.loads(cfg.read_text())['send_usage_stats'] is not False:
        raise RuntimeError('usage stats enabled')
    data = np.asarray(out.dataobj).transpose(2, 1, 0)
    ids = {name: i for i, name in class_map['total'].items()}
    return {name: data == ids[name] for name in LABELS}


def stage_masks(run):
    import nibabel as nib
    import slicer_seg
    img, info = _scan(run)
    lab = nib.load(run / '02-segment' / 'labels.nii.gz')
    if not np.allclose(lab.affine, img.affine, rtol=0, atol=1e-5):
        raise ValueError('label frame differs from scan frame')
    labels = np.asarray(lab.dataobj).transpose(2, 1, 0)
    # Missing structures stay missing: they are recorded, never filled in.
    segments = [(name, COLOURS[name], labels == value) for value, name in enumerate(LABELS, 1)
                if (labels == value).any()]
    dest = run / '03-masks'
    dest.mkdir()
    path = dest / 'Segmentation.seg.nrrd'
    slicer_seg.write(path, segments, info['xyz_to_lps'])
    again, frame = slicer_seg.read(path)
    if not np.allclose(frame, info['xyz_to_lps'], rtol=0, atol=1e-6):
        raise ValueError('segmentation frame changed on reopen')
    for (n0, c0, m0), (n1, c1, m1) in zip(segments, again, strict=True):
        if n0 != n1 or c0 != c1 or not np.array_equal(m0, m1):
            raise ValueError(f'{n0}: segmentation changed on reopen')
    # The scan beside its masks, so both open together in Slicer for editing.
    import SimpleITK as sitk
    lps = np.array(info['xyz_to_lps'])
    spacing = np.linalg.norm(lps[:3, :3], axis=0)
    scan = sitk.GetImageFromArray(np.asarray(img.dataobj).transpose(2, 1, 0))
    scan.SetSpacing(spacing.tolist())
    scan.SetOrigin(lps[:3, 3].tolist())
    scan.SetDirection((lps[:3, :3] / spacing).ravel().tolist())
    sitk.WriteImage(scan, str(dest / 'scan.nrrd'), useCompression=True)
    _save(dest / 'masks.json', dict(segments=[n for n, _, _ in segments], sha256=_sha(path)))
    return dict(segments=len(segments))


def _on_scan_grid(mask, seg_lps, scan_lps, shape_zyx, name):
    """Place a (possibly Slicer-cropped) mask back on the scan grid, or refuse.

    The segmentation must share the scan's axes and spacing and sit on its voxel lattice.
    This catches a reflected or resampled mask before it becomes geometry. Foreground on
    the real scan edge still fails later in the adapter: clipped anatomy is never capped.
    """
    if not np.allclose(seg_lps[:3, :3], scan_lps[:3, :3], rtol=0, atol=1e-6):
        raise ValueError(f'{name}: segmentation axes or spacing differ from the scan')
    offset = np.linalg.solve(scan_lps, seg_lps[:, 3])[:3]
    if not np.allclose(offset, np.round(offset), rtol=0, atol=1e-3):
        raise ValueError(f'{name}: segmentation is off the scan voxel lattice')
    x, y, z = np.round(offset).astype(int)
    full = np.zeros(shape_zyx, bool)
    if min(x, y, z) < 0 or any(o + n > m for o, n, m in zip((z, y, x), mask.shape, shape_zyx)):
        raise ValueError(f'{name}: segmentation extends beyond the scan')
    full[z:z + mask.shape[0], y:y + mask.shape[1], x:x + mask.shape[2]] = mask
    return full


def stage_meshes(run):
    import slicer_seg
    from label_surface import surface, export
    from mask_adapter import build
    segments, lps = slicer_seg.read(run / '03-masks' / 'Segmentation.seg.nrrd')
    _, info = _scan(run)
    scan = np.array(info['xyz_to_lps'])
    segments = [(n, c, _on_scan_grid(m, lps, scan, info['shape_zyx'], n)) for n, c, m in segments]
    parts = {name: (mask, FLIP @ scan) for name, _, mask in segments}
    result = build(parts, surface)
    dest = run / '04-meshes'
    dest.mkdir()
    records = []
    for name, colour, _ in segments:
        pieces = result[name]
        for i, (v, f) in enumerate(pieces, 1):
            obj = f'{name}_{i}' if len(pieces) > 1 else name
            path = dest / f'{obj}.obj'
            export(path, v, f)
            a, b, c = v[f].transpose(1, 0, 2)
            cross = np.cross(b - a, c - a)
            vol6 = np.einsum('ij,ij->i', a, cross)
            centroid = ((a + b + c) * vol6[:, None]).sum(0) / (4 * vol6.sum())
            records.append(dict(object=obj, label=name, piece=i, pieces=len(pieces), colour=colour,
                                file=path.name, sha256=_sha(path), vertices=len(v), faces=len(f),
                                volume_mm3=float(vol6.sum() / 6), centroid_ras=centroid.tolist(),
                                bounds_ras=[v.min(0).tolist(), v.max(0).tolist()]))
    _save(dest / 'meshes.json', dict(frame='RAS mm', meshes=records))
    return dict(objects=[r['object'] for r in records])


def stage_overlays(run):
    """Three orthogonal scan planes through the centre of all structures, in RAS mm."""
    import nibabel as nib
    img, info = _scan(run)
    vol = np.asarray(img.dataobj, dtype=np.float32).transpose(2, 1, 0)
    labels = np.asarray(nib.load(run / '02-segment' / 'labels.nii.gz').dataobj).transpose(2, 1, 0)
    kk, rr, _ = [int(round((a.min() + a.max()) / 2)) for a in np.nonzero(labels)]
    # Sagittal through the first structure found (normally the left kidney), so all planes cut tissue.
    cc = int(round(np.nonzero(labels == labels[labels > 0].min())[2].mean()))
    Z, Y, X = vol.shape
    ras = np.array(info['xyz_to_ras'])

    def world(points_xyz):
        p = np.asarray(points_xyz, float)
        return (p @ ras[:3, :3].T + ras[:3, 3]).tolist()

    lo = -0.5
    planes = {
        # name: (image[v, u], corners at (u0,v0),(u1,v0),(u1,v1),(u0,v1)) in voxel XYZ
        'axial': (vol[kk], [(lo, lo, kk), (X + lo, lo, kk), (X + lo, Y + lo, kk), (lo, Y + lo, kk)]),
        'coronal': (vol[:, rr, :], [(lo, rr, lo), (X + lo, rr, lo), (X + lo, rr, Z + lo), (lo, rr, Z + lo)]),
        'sagittal': (vol[:, :, cc], [(cc, lo, lo), (cc, Y + lo, lo), (cc, Y + lo, Z + lo), (cc, lo, Z + lo)]),
    }
    dest = run / '05-overlays'
    dest.mkdir()
    arrays, meta = {}, {}
    for name, (image, corners) in planes.items():
        arrays[name] = np.clip((image - (40 - 200)) / 400, 0, 1).astype(np.float32)  # W400 L40
        meta[name] = dict(corners_ras=world(corners), size_vu=list(image.shape))
    meta['index_zyx'] = [kk, rr, cc]
    np.savez_compressed(dest / 'overlays.npz', **arrays)
    np.savez_compressed(dest / 'labels.npz', labels=labels)  # for the reopen alignment check
    _save(dest / 'overlays.json', meta)
    return dict(planes=list(planes))


def main():
    stage, run = sys.argv[1], Path(sys.argv[2]).resolve()
    t = time.monotonic()
    if stage == 'segment':
        out = stage_segment(run, sys.argv[3], sys.argv[4:] == ['partial'])
    else:
        out = dict(source=stage_source, import_=stage_import, masks=stage_masks, meshes=stage_meshes,
                   overlays=stage_overlays)[stage.replace('import', 'import_')](run)
    out['seconds'] = round(time.monotonic() - t, 2)
    print(json.dumps({stage: out}, sort_keys=True))


if __name__ == '__main__':
    main()
