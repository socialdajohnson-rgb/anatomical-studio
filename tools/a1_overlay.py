"""Build an unscored, local-only aid for the original A1 viewer."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import zlib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / 'private/as366'
PILOT = ROOT / 'private/pilot'
sha = lambda b: hashlib.sha256(b).hexdigest()

def original():
    record = json.loads((PILOT/'A1-AS275-observations-01.json').read_bytes())
    receipt = (PILOT/'A1-review.json').read_bytes()
    doc = (PILOT/'A1-review.html').read_bytes()
    assert sha(receipt) == record['receipt_sha256']
    receipt = json.loads(receipt)
    assert sha(doc) == receipt['viewer'] == record['viewer_sha256']
    span, code = doc.split(b'<script id="volume" type="application/octet-stream">',1)[1].split(b'</script>',1)
    meta = json.loads(code.split(b'const meta=',1)[1].split(b';',1)[0])
    raw = zlib.decompress(base64.b64decode(span,validate=True))
    assert sha(raw) == receipt['volume'] == meta['digest']
    assert meta['shape'] == receipt['shape'] and meta['spacing'] == receipt['spacing']
    volume = np.frombuffer(raw,dtype={2:'<i2',4:'<f4'}[meta['bytes']]).reshape(meta['shape'])
    assert volume.size == receipt['samples'] == 65798144
    return doc,volume,meta

def grid(meta):
    dz,dy,dx = meta['spacing']
    return np.diag([-dx,-dy,dz,1.0])

def prepare():
    _,volume,meta = original()
    with (DIR/'source.npz').open('xb') as f:
        np.savez(f, data=volume.transpose(2,1,0), affine=grid(meta))


def guide_for(mask):
    assert mask.ndim == 3 and mask.dtype == np.uint8
    assert np.isin(mask,[0,1]).all() and mask.any() and not mask.all()
    coords = np.argwhere(mask)
    def central(points):
        distance = ((points-points.mean(axis=0))**2).sum(axis=1)
        return points[distance.argmin()].tolist()
    guide = dict(digest=sha(mask.tobytes()),center=central(coords),first=[],mid=[],last=[])
    for axis in range(3):
        indices = np.unique(coords[:,axis])
        for key,idx in [('first',0),('mid',len(indices)//2),('last',-1)]:
            guide[key].append(central(coords[coords[:,axis]==indices[idx]]))
    return guide

def render(doc,mask):
    guide = guide_for(mask)
    data = base64.b64encode(zlib.compress(mask.tobytes())).decode('ascii')
    js = (ROOT/'review/spleen.js').read_text()
    html = doc.decode()
    edits = [
        ('<h1>Three-plane review</h1><p>Explore the same point from three directions. Coverage review pending.</p>',
         '<h1>Spleen review</h1><p>Gold shows a model estimate. Toggle it off to inspect the original scan.</p>'),
        ('<button id="reset">','<label style="color:#ffc96d"><input type="checkbox" id="tint" checked>Gold overlay</label><button id="locate">Find estimate</button><button id="reset">'),
        ('<main id="panels">','<p>In each view, check the first and last highlighted slices. Scroll beyond both ends. Is the whole spleen visible? If you cannot tell, choose Unsure. The model may miss part of it.</p><main id="panels">'),
        ('<script id="volume"',f'<script id="region" type="application/octet-stream">{data}</script>\n<script id="volume"'),
        ('function draw(){','const guide='+json.dumps(guide)+';\n'+js+'\nfunction draw(){'),
        ('v.ctx.putImageData','tintFrame(g,point,v.image.data);\n    v.ctx.putImageData'),
        ('frames=titles.map(makePanel);','await loadRegion(); frames=titles.map(makePanel); frames.forEach(guidePanel); feedback();'),
        ('Volume verified · Three synchronized views · Display scaled to physical spacing','Unscored · Volume and overlay verified · Report each view as Complete, Clipped or Unsure'),
        ('Reformatted, scaled and displayed in grayscale.', 'Reformatted with a local TotalSegmentator overlay.'),
    ]
    for key,value in edits:
        assert html.count(key)==1
        html=html.replace(key,value)
    return html.encode()

def build():
    doc,volume,meta=original()
    with np.load(DIR/'source.npz',allow_pickle=False) as src:
        assert np.array_equal(src['data'],volume.transpose(2,1,0))
        assert np.array_equal(src['affine'],grid(meta))
    with np.load(DIR/'result/mask.npz',allow_pickle=False) as result:
        mask=result['mask']
        assert mask.shape==volume.shape
        assert np.allclose(result['affine'],grid(meta),atol=1e-5,rtol=0)
    page=render(doc,mask)
    assert page.split(b'id="volume"',1)[1].split(b'</script>',1)[0]==doc.split(b'id="volume"',1)[1].split(b'</script>',1)[0]
    payload=page.split(b'id="region" type="application/octet-stream">')[1].split(b'</script>')[0]
    assert zlib.decompress(base64.b64decode(payload,validate=True))==mask.tobytes()
    with (DIR/'spleen.html').open('xb') as f:
        f.write(page)
    with (DIR/'receipt.json').open('x') as f:
        json.dump(dict(viewer=sha(doc),page=sha(page),mask=sha(mask.tobytes()),scored=False,
                       observations=sha((PILOT/'A1-AS275-observations-01.json').read_bytes()),
                       weights=sha((ROOT/'evidence/AS-327-models.sha256').read_bytes()),
                       lock=sha((ROOT/'plan/seg-cpu.lock').read_bytes())),f)

if __name__ == '__main__':
    if not __debug__ or sys.argv[1:] not in (['prepare'],['build']):
        raise SystemExit(1)
    (prepare if sys.argv[1]=='prepare' else build)()
