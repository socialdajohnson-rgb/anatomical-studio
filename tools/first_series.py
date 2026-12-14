"""AS-161. Private, one-time public A1 intake. Default command is offline verification."""
import argparse
import hashlib
import http.client
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import time
import warnings

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pydicom
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, ImplicitVRLittleEndian
from pydicom.multival import MultiValue
from pilot_preflight import ROOT, FIRST_SHA, Refused, require, first_manifest, check_ab_headers
from transfer_guard import Meter, CAP_BYTES
from pixel_budget import pixel_budget
import storage

DIR=ROOT/'private'/'pilot'
METER=DIR/'scan-meter.json'
BLOB=DIR/'A1.bin'
HASHES=DIR/'A1-inventory.json'
LIMIT=CAP_BYTES-69307
TOTAL=131902788
MAX_OBJECT=16*1024**2
SYNTAXES=(str(ImplicitVRLittleEndian),str(ExplicitVRLittleEndian))
HOST='idc-open-data.s3.amazonaws.com'
STRINGS=('PatientID','PatientAge','SeriesInstanceUID','StudyInstanceUID','SOPInstanceUID',
         'FrameOfReferenceUID','Modality','PhotometricInterpretation','SOPClassUID')
INTEGERS=('Rows','Columns','BitsAllocated','BitsStored','HighBit','SamplesPerPixel',
          'PixelRepresentation','NumberOfFrames')
REALS=('SliceThickness','RescaleSlope','RescaleIntercept')
VECTORS=('ImagePositionPatient','ImageOrientationPatient','PixelSpacing')
TAGS=STRINGS+INTEGERS+REALS+VECTORS+('ImageType',)


def header(raw):
    require(0<len(raw)<=MAX_OBJECT, 'size')
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        data=pydicom.dcmread(BytesIO(raw),force=False,stop_before_pixels=True,
                             specific_tags=list(TAGS))
        meta=data.file_meta
        require(meta.TransferSyntaxUID in SYNTAXES, 'syntax')
        require(data.SOPClassUID==meta.MediaStorageSOPClassUID==CTImageStorage, 'ct_class')
        require(data.SOPInstanceUID==meta.MediaStorageSOPInstanceUID, 'file_identity')
        result={'TransferSyntaxUID':str(meta.TransferSyntaxUID)}
        for name in TAGS:
            if name not in data:
                continue
            value=data[name].value
            if name in STRINGS:
                require(value is None or isinstance(value,str),'string')
                result[name]='' if value is None else str(value)
            elif name in INTEGERS:
                require(isinstance(value,int) and not isinstance(value,bool),'integer')
                result[name]=int(value)
            elif name in REALS:
                # Empty optional thickness provides no measurement. Geometry still
                # requires the projected position of every slice to establish spacing.
                if name=='SliceThickness' and value is None:
                    continue
                require(value is not None, 'empty_transform')
                result[name]=float(value)
            elif name in VECTORS:
                require(isinstance(value,MultiValue),'vector')
                result[name]=[float(v) for v in value]
            else:
                parts=list(value) if isinstance(value,MultiValue) else [value]
                require(all(isinstance(v,str) and v.strip() for v in parts),'image_type')
                result[name]=[str(v) for v in parts]
        return result


def chunks(entries, get, hashes):
    """Yield bytes before subsequent validation, so the meter charges even failed reads."""
    offset=0
    for key,size,tag in entries:
        reply=get(key,tag)
        try:
            require(reply.status==200, 'http_status')
            for field,expected in [('Content-Length',[str(size)]),('ETag',[tag]),
                                   ('Content-Encoding',None),('Transfer-Encoding',None),
                                   ('Content-Range',None)]:
                require(reply.headers.get_all(field)==expected, 'response_metadata')
            hashed=hashlib.sha256()
            validator=hashlib.md5(usedforsecurity=False)
            left=size
            while left:
                n=min(left,65536)
                block=reply.read(n)
                require(type(block) is bytes and block,'truncated')
                yield block
                require(len(block)<=n,'long_read')
                hashed.update(block)
                validator.update(block)
                left-=len(block)
            # For this pinned set of single-part objects additionally compare the
            # observed bytes to the 32-hex validator. This is not a general ETag rule.
            require(validator.hexdigest()==tag.strip('"'),'object_checksum')
            hashes.append(dict(offset=offset,size=size,sha256=hashed.hexdigest()))
            offset+=size
        finally:
            reply.close()


def fetch_once():
    require(not (ROOT/'runs/return/STOP').exists(),'stopped')
    require(storage.check(1024**3)['fits'],'storage')
    entries=first_manifest()
    require(len(entries)==251 and sum(x[1] for x in entries)==TOTAL,'manifest')
    require(DIR.resolve()==DIR and DIR.parent.resolve()==DIR.parent,'directory')
    DIR.mkdir(mode=0o700,exist_ok=True)
    require(DIR.stat().st_uid==os.getuid() and not DIR.stat().st_mode&0o077,'directory')
    with Meter(str(METER),cap=LIMIT,tolerance=0) as meter:
        require(not meter.state['attempts'] and not os.path.lexists(HASHES)
                and not os.path.lexists(BLOB) and not os.path.lexists(str(BLOB)+'.part'),'existing')
        conn=http.client.HTTPSConnection(HOST,timeout=25)
        deadline=time.monotonic()+600
        def get(key,tag):
            require(time.monotonic()<deadline and not (ROOT/'runs/return/STOP').exists(),'stop')
            conn.request('GET','/'+key,headers={'Accept-Encoding':'identity','If-Match':tag})
            return conn.getresponse()
        hashes=[]
        try:
            record=meter.receive('AB',1,'pilot-A1',TOTAL,chunks(entries,get,hashes),str(BLOB))
        finally:
            conn.close()
        require(record['received']==TOTAL and len(hashes)==251,'total')
        with HASHES.open('x') as f:
            json.dump(dict(listing=FIRST_SHA,objects=hashes,sha256=record['sha256']),f)
            f.flush()
            os.fsync(f.fileno())


def readback(entries,inventory,stream):
    require(inventory['listing']==FIRST_SHA and len(inventory['objects'])==len(entries),'index')
    digest=hashlib.sha256()
    headers=[]
    for (_,size,tag),item in zip(entries,inventory['objects'],strict=True):
        require(item['offset']==stream.tell() and item['size']==size<=MAX_OBJECT,'extent')
        raw=stream.read(size)
        require(len(raw)==size and hashlib.sha256(raw).hexdigest()==item['sha256']
                and hashlib.md5(raw,usedforsecurity=False).hexdigest()==tag.strip('"'),'digest')
        digest.update(raw)
        headers.append(header(raw))
    require(not stream.read(1) and digest.hexdigest()==inventory['sha256'],'container')
    return headers


def verify():
    entries=first_manifest()
    for path in (METER,HASHES,BLOB):
        require(path.resolve(strict=True)==path and path.is_file() and not path.stat().st_mode&0o077,
                'private_file')
    require(BLOB.stat().st_size==TOTAL and HASHES.stat().st_size<128000,'extent')
    with Meter(str(METER),cap=LIMIT,tolerance=0) as meter:
        inventory=json.loads(HASHES.read_bytes())
        hits=[a for a in meter.state['attempts'] if a['series']=='pilot-A1']
        require(len(hits)==1 and hits[0]['status']=='received' and hits[0]['received']==TOTAL
                and hits[0]['sha256']==inventory['sha256'],'receipt')
        with BLOB.open('rb') as stream:
            headers=readback(entries,inventory,stream)
    source=check_ab_headers('A',[],headers)
    estimate=pixel_budget(headers,SYNTAXES,2*1024**3)
    require(estimate['ok'],'pixel_budget')
    return dict(objects=len(headers), received_bytes=TOTAL, integrity='verified',
                age_evidence=source, technical_headers='pass',
                minimum_pixel_bytes=estimate['required_bytes'], visual_coverage='pending')


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('--acquire-first-public-series',action='store_true')
    args=parser.parse_args()
    try:
        if args.acquire_first_public_series:
            fetch_once()
        print(json.dumps(verify()))
    except Refused as err:
        print('held',str(err))
        sys.exit(1)
    except Exception as err:
        print('held',type(err).__name__)
        sys.exit(1)
