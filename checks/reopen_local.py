"""AS-231. Optional local-only reopening test. Prints no identifying or image content."""
from pathlib import Path
import sys
import hashlib
import json
import base64
import zlib
from io import BytesIO
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import local_planes as view
from pilot_preflight import require
import numpy as np

def run():
    src=view.source
    src.verify()
    receipt=json.loads(view.OUT.with_suffix('.json').read_bytes())
    document=view.OUT.read_bytes()
    require(hashlib.sha256(document).hexdigest()==receipt['viewer'],'viewer_hash')
    inventory=json.loads(src.HASHES.read_bytes())
    require(inventory['sha256']==receipt['source'],'source_hash')
    payload=document.split(b'<script id="volume" type="application/octet-stream">',1)[1]
    span,code=payload.split(b'</script>',1)
    meta=json.loads(code.split(b'const meta=',1)[1].split(b';',1)[0])
    raw=zlib.decompress(base64.b64decode(span,validate=True))
    require(hashlib.sha256(raw).hexdigest()==receipt['volume']==meta['digest'],'volume_hash')
    volume=np.frombuffer(raw,dtype={2:'<i2',4:'<f4'}[meta['bytes']]).reshape(meta['shape'])
    require(volume.size==receipt['samples'] and meta['spacing']==receipt['spacing'],'metadata')
    del raw,span,payload,document
    with src.BLOB.open('rb') as stream:
        h=src.readback(src.first_manifest(),inventory,stream)
        positions=np.asarray([row['ImagePositionPatient'] for row in h])
        rowdir,coldir=np.asarray(h[0]['ImageOrientationPatient']).reshape(2,3)
        dy,dx=h[0]['PixelSpacing']
        height,width=h[0]['Rows'],h[0]['Columns']
        corners=[positions+i*dx*rowdir+j*dy*coldir for i in (0,width-1) for j in (0,height-1)]
        origin=np.min(np.concatenate(corners),axis=0)
        steps=np.asarray(meta['spacing'][::-1])
        # Independently project stored row/column positions into physical LPS.
        rows=np.arange(height)[:,None,None]*dy*coldir
        cols=np.arange(width)[None,:,None]*dx*rowdir
        seen=set()
        tested=0
        for i,record in enumerate(inventory['objects']):
            stream.seek(record['offset'])
            ds=view.pydicom.dcmread(BytesIO(stream.read(record['size'])),force=False,
                                     specific_tags=['PixelData'])
            words=np.frombuffer(ds.PixelData,dtype='<u2').reshape(height,width).astype(np.int32)
            mod=2**h[i]['BitsStored']
            half=mod//2 if h[i]['PixelRepresentation'] else 0
            values=((words+half)%mod-half)*h[i]['RescaleSlope']+h[i]['RescaleIntercept']
            xyz=(positions[i]-origin+rows+cols)/steps
            index=np.rint(xyz).astype(np.int32)
            require(np.abs(xyz-index).max()<0.01 and index.min()>=0 and
                    np.all(index.max(axis=(0,1))<volume.shape[::-1]),'coordinate_bounds')
            seen.add(tuple(index[0,0]))
            target=volume[index[:,:,2],index[:,:,1],index[:,:,0]]
            require(np.array_equal(values.astype('<f4'),target),'voxel_location')
            tested+=target.size
        require(len(seen)==len(h) and tested==volume.size,'sample_count')
        return tested

if __name__=='__main__':
    try:
        print('Verified viewer content and physical coordinates for',run(),'samples')
    except Exception as exc:
        print('Local verification held',type(exc).__name__)
        sys.exit(1)
