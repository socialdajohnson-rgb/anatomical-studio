"""Synthetic only. No network, no production scans."""
from email.message import Message
import hashlib
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import first_series as s
from pydicom.dataset import Dataset, FileMetaDataset


def fixture(age=None, implicit=False, extra=None):
    ds=Dataset()
    ds.file_meta=FileMetaDataset()
    ds.file_meta.TransferSyntaxUID=s.ImplicitVRLittleEndian if implicit else s.ExplicitVRLittleEndian
    ds.SOPClassUID=s.CTImageStorage
    ds.SOPInstanceUID='2.25.1234'
    ds.PatientName='DO_NOT_EXPORT'
    ds.PatientID='synthetic'
    ds.Modality='CT'
    ds.Rows=ds.Columns=1
    ds.BitsAllocated=16
    ds.PixelData=bytes(2)
    ds.ImageType=['ORIGINAL','PRIMARY']
    ds.PixelSpacing=[0.7,0.8]
    if age is not None:
        ds.PatientAge=age
    for key,value in (extra or {}).items():
        setattr(ds,key,value)
    out=BytesIO()
    s.pydicom.dcmwrite(out,ds,enforce_file_format=True)
    return out.getvalue()


def entry(data):
    return ('demo',len(data),'"'+hashlib.md5(data,usedforsecurity=False).hexdigest()+'"')


class Reply(BytesIO):
    status=200
    def __init__(self,data):
        super().__init__(data)
        self.headers=Message()
        self.headers['Content-Length']=str(len(data))
        self.headers['ETag']=entry(data)[2]
        self.requests=[]
    def read(self,n):
        self.requests.append(n)
        return super().read(n)


class First(unittest.TestCase):
    def test_age_and_selective_read(self):
        for implicit in (True,False):
            for age in (None,'','024Y'):
                h=s.header(fixture(age,implicit))
                self.assertEqual(h.get('PatientAge'),age)
                self.assertEqual('PatientAge' in h,age is not None)
                self.assertFalse({'PatientName','PixelData'} & h.keys())
                self.assertNotIn('DO_NOT_EXPORT',str(h))
                self.assertEqual(h['PixelSpacing'],[0.7,0.8])
                self.assertEqual(h['ImageType'],['ORIGINAL','PRIMARY'])

    def test_empty_optional_thickness_does_not_supply_spacing(self):
        for implicit in (False, True):
            h=s.header(fixture(implicit=implicit,extra={'SliceThickness':None}))
            self.assertNotIn('SliceThickness',h)
            self.assertNotIn('ImagePositionPatient',h)
            self.assertEqual(s.header(fixture(extra={'SliceThickness':2.5}))['SliceThickness'],2.5)
            for field in ('RescaleSlope','RescaleIntercept'):
                with self.assertRaises(s.Refused):
                    s.header(fixture(extra={field:None}))

    def test_binding_and_reopen(self):
        a,b=fixture(),fixture('018Y',True)
        entries=[entry(a),entry(b)]
        replies=[Reply(b),Reply(a)]
        meta={'objects':[],'listing':s.FIRST_SHA}
        raw=b''.join(s.chunks(entries,lambda *_:replies.pop(),meta['objects']))
        meta['sha256']=hashlib.sha256(raw).hexdigest()
        self.assertEqual(len(s.readback(entries,meta,BytesIO(raw))),2)
        for broken in (raw[:-1],raw+b'x',bytes([1])+raw[1:]):
            with self.assertRaises(s.Refused):
                s.readback(entries,meta,BytesIO(broken))
        meta['objects'][1]['offset']-=1
        with self.assertRaises(s.Refused):
            s.readback(entries,meta,BytesIO(raw))

    def test_metadata_failures(self):
        for field,value in [('Content-Length','3'),('Content-Encoding','gzip'),('ETag','x'),
                            ('Content-Range','x'),('Transfer-Encoding','chunked'),('status',302)]:
            reply=Reply(b'abc')
            if field=='status':
                reply.status=value
            else:
                reply.headers[field]=value
            with self.assertRaises(s.Refused):
                list(s.chunks([entry(b'abc')],lambda *_:reply,[]))
            self.assertTrue(reply.closed)
            self.assertFalse(reply.requests)

    def test_failure_charges_and_stops(self):
        for bad in (b'xxx',b'ab'):
            with tempfile.TemporaryDirectory() as root:
                reply=Reply(b'abc')
                reply.write(bad)
                reply.truncate()
                reply.seek(0)
                seen=[]
                def get(*args):
                    seen.append(True)
                    return reply
                stream=s.chunks([entry(b'abc')]*2,get,[])
                with s.Meter(root+'/meter',tolerance=0) as meter,self.assertRaises(s.Refused):
                    meter.receive('AB',1,'test',6,stream,root+'/out')
                self.assertTrue(reply.closed)
                self.assertEqual(len(seen),1)
                self.assertFalse(Path(root+'/out').exists())
                with s.Meter(root+'/meter',tolerance=0) as meter:
                    self.assertEqual(meter.spent,len(bad))

    def test_exact_chunk_bound(self):
        payload=b'a'*65537
        reply=Reply(payload)
        self.assertEqual(b''.join(s.chunks([entry(payload)],lambda *_:reply,[])),payload)
        self.assertEqual(reply.requests,[65536,1])

    def test_duplicate_refused_before_transport(self):
        with tempfile.TemporaryDirectory() as root,patch.object(s,'DIR',Path(root)), \
                patch.object(s,'METER',Path(root)/'meter'),patch.object(s,'BLOB',Path(root)/'blob'), \
                patch.object(s,'HASHES',Path(root)/'hashes'),patch.object(s.http.client,'HTTPSConnection') as net, \
                patch.object(s.storage,'check',return_value={'fits':True}), \
                patch.object(s,'first_manifest',return_value=[entry(b'a')]*251),patch.object(s,'TOTAL',251):
            s.BLOB.touch()
            with self.assertRaises(s.Refused):
                s.fetch_once()
            net.assert_not_called()


if __name__=='__main__':
    unittest.main()
