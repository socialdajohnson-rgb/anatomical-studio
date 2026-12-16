"""Offline browser dashboard for one anatomy run: one self-contained HTML file.

Usage: anatomy_web.py RUN_DIR   ->  RUN_DIR/07-dashboard/Anatomy-<NAME>.html

The page embeds the smooth browser meshes (04-meshes/web), the CT as a 3D texture and the
label volume, all gzip-compressed. It runs from a local file with no server, and its
Content-Security-Policy forbids every network request. It embeds scan data: keep it private.

Volume: in-plane block-averaged so the larger side is at most 256 voxels; slices kept.
HU coding as in the atlas: byte = (HU + 1024) / 8. Label volume: 0 outside the body
outline, 255 inside the body but unsegmented, otherwise the segmentation label.
"""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import anatomy_palette as pal  # noqa: E402
import scan_core  # noqa: E402
from anatomy_run import hu_code  # noqa: E402

MAX_SIDE = 256
TEMPLATE = HERE / 'viewer.html'


def volumes(run, labels, body):
    img, info = scan_core._scan(run)
    hu = np.asarray(img.dataobj, np.float32).transpose(2, 1, 0)
    Z, Y, X = hu.shape
    f = max(1, int(np.ceil(max(X, Y) / MAX_SIDE)))
    Xd, Yd = X // f, Y // f
    ct = hu[:, :Yd * f, :Xd * f].reshape(Z, Yd, f, Xd, f).mean((2, 4))
    pick = (slice(None), slice(f // 2, Yd * f, f), slice(f // 2, Xd * f, f))
    lab = np.where(labels[pick] > 0, labels[pick], np.where(body[pick], 255, 0)).astype(np.uint8)
    ras = np.array(info['xyz_to_ras'])
    # World RAS mm -> texture coordinates: u = (x + 0.5) / (f * Xd) on the full voxel grid x.
    scale = np.diag([1 / (f * Xd), 1 / (f * Yd), 1 / Z, 1.])
    scale[:3, 3] = [.5 / (f * Xd), .5 / (f * Yd), .5 / Z]
    to_tex = scale @ np.linalg.inv(ras)
    corners = np.array([[x, y, z, 1] for x in (-.5, X - .5) for y in (-.5, Y - .5) for z in (-.5, Z - .5)])
    w = (corners @ ras.T)[:, :3]
    return hu_code(ct), lab, dict(shape_xyz=[Xd, Yd, Z], factor=f, to_tex=to_tex.T.ravel().tolist(),
                                  bounds=[w.min(0).tolist(), w.max(0).tolist()],
                                  spacing_mm=np.linalg.norm(ras[:3, :3], axis=0).tolist())


def pack_meshes(run, records, label_of):
    data = []
    for record in records:
        with np.load(run / '04-meshes' / record['web_file'],allow_pickle=False) as archive:
            v, f = archive['v'], archive['f']
        if (v.ndim != 2 or v.shape[1] != 3 or not np.isfinite(v).all() or not len(v)
                or f.ndim != 2 or f.shape[1] != 3 or not len(f) or f.dtype.kind not in 'iu'
                or f.min() < 0 or f.max() >= len(v)):
            raise ValueError('Malformed web surface')
        data.append(dict(v=v,f=f))
    lo = np.min([d['v'].min(0) for d in data], 0).astype(np.float64)
    hi = np.max([d['v'].max(0) for d in data], 0).astype(np.float64)
    span = np.maximum(hi - lo, 1e-6)
    blob, objects = bytearray(), []
    for r, d in zip(records, data):
        name = r['object']
        q = np.round((d['v'] - lo) / span * 65535).astype('<u2')
        idx = d['f'].astype('<u4').ravel()
        v_off = len(blob)
        blob += q.tobytes()
        blob += b'\0' * (-len(blob) % 4)
        i_off = len(blob)
        blob += idx.tobytes()
        kind = 'body' if name == 'body' else 'interior' if '__' in name else 'structure'
        objects.append(dict(name=name, label=pal.pretty(name), group=pal.group(name), colour=pal.colour(name),
                            kind=kind, parent=r.get('parent'), flags=r['flags'], label_index=label_of.get(name),
                            v_off=v_off, v_count=len(q), i_off=i_off, i_count=len(idx),
                            centre=((d['v'].min(0) + d['v'].max(0)) / 2).round(2).tolist(),
                            size=(d['v'].max(0) - d['v'].min(0)).round(2).tolist()))
    return bytes(blob), objects, lo.tolist(), span.tolist()


def b64gz(raw):
    return base64.b64encode(gzip.compress(raw, 6, mtime=0)).decode('ascii')


def main(run=None):
    run = Path(sys.argv[1] if run is None else run).resolve()
    info = pal.case_info(run)
    case = info['name']
    meshes = json.loads((run / '04-meshes' / 'meshes.json').read_text())
    interior_path = run / '04-meshes' / 'interior.json'
    interior = json.loads(interior_path.read_text()) if interior_path.exists() else dict(meshes=[], failed={})
    segs = json.loads((run / '02-segment' / 'labels.json').read_text())
    label_of = {name: int(i) for i, name in segs['table'].items()}
    labels = np.load(run / '02-segment' / 'labels.npy')
    body = np.load(run / '02-segment' / 'body.npy')
    ct, lab, vol = volumes(run, labels, body)
    blob, objects, lo, span = pack_meshes(run, meshes['meshes'] + interior['meshes'], label_of)
    meta = dict(case=case, kind=info['kind'], source=info['source'], volume=vol, mesh_lo=lo, mesh_span=span,
                objects=objects, groups=[g for g in pal.GROUPS if any(o['group'] == g for o in objects)],
                labels={str(i): dict(name=n, label=pal.pretty(n), colour=pal.colour(n))
                        for n, i in label_of.items()},
                tissues=[dict(name=n, hu=h, colour=c) for n, h, c in pal.TISSUES],
                not_found=segs['not_found'], failed=sorted({**meshes['failed'], **interior['failed']}),
                note=('Shapes are automatic estimates from segmentation, provisional and unreviewed. '
                      'Interior detail layers are named by CT intensity only. Not for diagnosis.'))
    html = TEMPLATE.read_text()
    for key, value in (('__CASE__', case), ('__META__', json.dumps(meta, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')),
                       ('__MESH__', b64gz(blob)), ('__CT__', b64gz(ct.tobytes())),
                       ('__LAB__', b64gz(lab.tobytes()))):
        if html.count(key) < 1:
            raise ValueError(f'template lacks {key}')
        html = html.replace(key, value)
    dest = run / '07-dashboard'
    dest.mkdir(exist_ok=True)
    out = dest / f'Anatomy-{case}.html'
    out.write_text(html)
    report = dict(template_sha256=hashlib.sha256(TEMPLATE.read_bytes()).hexdigest(), file=out.name, bytes=out.stat().st_size, sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
                  objects=len(objects), triangles=sum(o['i_count'] for o in objects) // 3,
                  volume_xyz=vol['shape_xyz'], in_plane_factor=vol['factor'])
    (dest / 'dashboard.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
