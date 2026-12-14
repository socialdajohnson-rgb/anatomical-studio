"""Build the private A1 viewer offline. Only exact signed axis permutations are supported."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import warnings
import zlib

import numpy as np
import pydicom
sys.path.insert(0,str(Path(__file__).resolve().parent))
import first_series as source
from pilot_preflight import require, Refused
from pixel_budget import pixel_budget

ROOT=source.ROOT
LIMIT=2*1024**3
OUT=source.DIR/'A1-review.html'


def geometry(headers):
    require(len(headers)>=2,'stack')
    x,y=np.asarray(headers[0]['ImageOrientationPatient'],dtype=float).reshape(2,3)
    basis=np.array([x,y,np.cross(x,y)])
    require(np.isin(basis,(-1.,0.,1.)).all() and np.array_equal(basis@basis.T,np.eye(3)),
            'requires_oblique_review')
    require(all(np.array_equal(h['ImageOrientationPatient'],basis[:2].ravel()) for h in headers),
            'inconsistent_axes')
    pos=np.array([h['ImagePositionPatient'] for h in headers],dtype=float)
    require(np.isfinite(pos).all() and pos.shape==(len(headers),3),'positions')
    projected=pos@basis.T
    order=np.argsort(projected[:,2])
    steps=np.diff(projected[order,2])
    step=float(np.median(steps))
    require(step>0 and np.max(abs(steps-step))<0.01 and
            np.max(np.ptp(projected[:,:2],axis=0))<0.01,'grid')
    dy,dx=headers[0]['PixelSpacing']
    require(all(h['PixelSpacing']==[dy,dx] for h in headers) and
            np.isfinite([dx,dy]).all() and min(dx,dy)>0,'spacing')
    # Rows of basis are the directions of storage x, y, z in LPS.
    xyz=np.argmax(abs(basis),axis=0)
    axes=tuple(int(2-i) for i in xyz[::-1])
    signs=tuple(int(basis[xyz[i],i]) for i in (2,1,0))
    spacing=tuple(float((dx,dy,step)[i]) for i in xyz[::-1])
    return order,axes,signs,spacing


def plane(raw,h):
    require(h['TransferSyntaxUID'] in source.SYNTAXES and len(raw)<=source.MAX_OBJECT,'syntax')
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        ds=pydicom.dcmread(BytesIO(raw),force=False,specific_tags=list(source.TAGS)+['PixelData'])
        require(ds.file_meta.TransferSyntaxUID==h['TransferSyntaxUID'] and
                ds.SOPInstanceUID==h['SOPInstanceUID'],'instance')
        require(len(ds.PixelData)==2*h['Rows']*h['Columns'],'pixel_length')
        native=ds.pixel_array
    require(native.shape==(h['Rows'],h['Columns']),'pixel_shape')
    # Check every sample against independent low-bit masking and sign extension.
    bits=h['BitsStored']
    reference=np.frombuffer(ds.PixelData,dtype='<u2').astype(np.int32)
    reference&=(1<<bits)-1
    if h['PixelRepresentation']:
        sign=1<<(bits-1)
        reference=(reference^sign)-sign
    require(np.array_equal(reference,native.ravel()),'sample_mismatch')
    with np.errstate(over='raise',invalid='raise'):
        values=native.astype(np.float64)*h['RescaleSlope']+h['RescaleIntercept']
        display=values.astype('<f4')
    require(np.isfinite(display).all() and np.allclose(values,display,rtol=1e-6,atol=1e-6),'range')
    return display


def load():
    require(source.storage.check(LIMIT)['fits'],'space')
    source.verify()
    inventory=json.loads(source.HASHES.read_bytes())
    with source.BLOB.open('rb') as stream:
        headers=source.readback(source.first_manifest(),inventory,stream)
        source.check_ab_headers('A',[],headers)
        require(pixel_budget(headers,source.SYNTAXES,LIMIT)['ok'],'budget')
        order,axes,signs,spacing=geometry(headers)
        shape=(len(order),headers[0]['Rows'],headers[0]['Columns'])
        require(np.prod(shape)*16<LIMIT,'viewer_budget')
        data=np.empty(shape,dtype='<f4')
        for out_index,index in enumerate(order):
            record=inventory['objects'][int(index)]
            stream.seek(record['offset'])
            raw=stream.read(record['size'])
            require(hashlib.sha256(raw).hexdigest()==record['sha256'],'changed')
            data[out_index]=plane(raw,headers[index])
    volume=data.transpose(axes)[::signs[0],::signs[1],::signs[2]]
    return volume,spacing,inventory['sha256']


def pack(volume,spacing):
    require(volume.ndim==3 and min(volume.shape)>1 and np.isfinite(volume).all(),'volume')
    require(len(spacing)==3 and min(spacing)>0 and np.isfinite(spacing).all(),'spacing')
    low,high=float(volume.min()),float(volume.max())
    require(high>low,'flat')
    dtype='<f4'
    if low>=-32768 and high<=32767 and np.array_equal(volume,volume.astype('<i2')):
        dtype='<i2'
    array=np.ascontiguousarray(volume,dtype=dtype)
    compressed=zlib.compress(memoryview(array).cast('B'),level=3)
    require(np.array_equal(np.frombuffer(zlib.decompress(compressed),dtype=dtype).reshape(array.shape),volume),
            'roundtrip')
    metadata=dict(shape=volume.shape,spacing=spacing,bytes=array.itemsize,
                  low=low,high=high,digest=hashlib.sha256(memoryview(array).cast('B')).hexdigest())
    return metadata,base64.b64encode(compressed)


def write(volume,spacing,dest):
    meta,encoded=pack(volume,spacing)
    view=ROOT/'review'
    template=(view/'planes.html').read_text().replace('/* CORE */',(view/'coordinates.js').read_text())
    require(template.count('@@META@@')==1 and template.count('@@DATA@@')==1,'template')
    a,b=template.replace('@@META@@',json.dumps(meta,allow_nan=False)).split('@@DATA@@')
    with dest.open('xb') as output:
        output.write(a.encode())
        output.write(encoded)
        output.write(b.encode())
        output.flush()
        os.fsync(output.fileno())
    return meta


def main():
    os.umask(0o077)
    if sys.argv[1:]:
        raise SystemExit('No arguments expected')
    require(not os.path.lexists(OUT),'already_built')
    volume,spacing,origin=load()
    with tempfile.TemporaryDirectory(dir=source.DIR) as temp:
        path=Path(temp)/'review.html'
        meta=write(volume,spacing,path)
        with path.open('rb') as stream:
            sha=hashlib.file_digest(stream,'sha256').hexdigest()
        receipt=dict(source=origin,viewer=sha,volume=meta['digest'],shape=meta['shape'],
                     spacing=spacing,coverage='pending',samples=int(volume.size))
        with OUT.with_suffix('.json').open('x') as f:
            json.dump(receipt,f)
            f.flush()
            os.fsync(f.fileno())
        os.link(path,OUT)
    print(json.dumps(dict(planes=3,samples=int(volume.size),encoding_bytes=meta['bytes'],
                          coverage='pending',pixel_crosscheck='pass',roundtrip='pass')))


if __name__=='__main__':
    try:
        main()
    except Refused as e:
        print('held',str(e))
        sys.exit(1)
    except Exception as e:
        print('held',type(e).__name__)
        sys.exit(1)
