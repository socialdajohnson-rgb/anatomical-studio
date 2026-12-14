"""AS-231. Offline synthetic checks only, independent of private scan bytes."""
import base64
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import local_planes as v
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, ImplicitVRLittleEndian
np=v.np


def stack():
    return [dict(ImagePositionPatient=[10,20,i*2],ImageOrientationPatient=[1,0,0,0,1,0],
                 PixelSpacing=[0.6,0.8]) for i in (2,0,1)]


def synthetic(signed=True,implicit=False,bad=False):
    d=Dataset()
    d.file_meta=FileMetaDataset()
    d.file_meta.TransferSyntaxUID=ImplicitVRLittleEndian if implicit else ExplicitVRLittleEndian
    d.SOPInstanceUID='2.25.999'
    d.SOPClassUID=CTImageStorage
    d.Rows=2
    d.Columns=3
    d.SamplesPerPixel=1
    d.PhotometricInterpretation='MONOCHROME2'
    d.BitsAllocated=16
    d.BitsStored=12
    d.HighBit=11
    d.PixelRepresentation=int(signed)
    d.RescaleSlope=2.5
    d.RescaleIntercept=-17
    d.PixelData=np.array([0,0xA001,0x07FF,0xF800,0x0FFF,0xF003],dtype='<u2').tobytes()
    if bad:
        d.PixelData=d.PixelData[:-2]
    buf=BytesIO()
    v.pydicom.dcmwrite(buf,d,enforce_file_format=True)
    return buf.getvalue()


class Planes(unittest.TestCase):
    def test_decode_both_encodings(self):
        for signed in (True,False):
            for implicit in (True,False):
                raw=synthetic(signed,implicit)
                got=v.plane(raw,v.source.header(raw))
                expect=np.array([[0,1,2047],[-2048,-1,3] if signed else [2048,4095,3]])
                np.testing.assert_array_equal(got,expect*2.5-17)

    def test_truncation(self):
        raw=synthetic(bad=True)
        with self.assertRaisesRegex(v.Refused,'pixel_length'):
            v.plane(raw,v.source.header(raw))

    def test_geometry(self):
        order,axes,signs,spacing=v.geometry(stack())
        self.assertEqual(list(order),[1,2,0])
        self.assertEqual(axes,(0,1,2))
        self.assertEqual(signs,(1,1,1))
        self.assertEqual(spacing,(2,0.6,0.8))

    def test_rotated_stack(self):
        h=stack()
        for row in h:
            row['ImageOrientationPatient']=[0,1,0,-1,0,0]
        order,axes,signs,spacing=v.geometry(h)
        self.assertEqual((axes,signs,spacing),((0,2,1),(1,1,-1),(2,0.8,0.6)))
        zyx=np.arange(24).reshape(3,2,4)
        result=zyx.transpose(axes)[::signs[0],::signs[1],::signs[2]]
        self.assertEqual(result[2,3,0],zyx[2,1,3])

    def test_geometry_refusals(self):
        for k,val in [('ImageOrientationPatient',[0,1,0,1,0,0]),
                      ('ImagePositionPatient',[10,20,2]),('ImagePositionPatient',[11,20,4]),
                      ('PixelSpacing',[0.7,0.8])]:
            h=stack()
            h[0][k]=val
            with self.assertRaises(v.Refused):
                v.geometry(h)
        h=stack()
        for row in h:
            row['ImageOrientationPatient']=[0.8,0.6,0,-0.6,0.8,0]
        with self.assertRaisesRegex(v.Refused,'oblique'):
            v.geometry(h)

    def test_lossless_storage(self):
        data=np.arange(24,dtype=np.float32).reshape(2,3,4)[:,::-1,:]-9
        for shift,dtype in [(0,'<i2'),(0.25,'<f4')]:
            meta,payload=v.pack(data+shift,(1,2,3))
            value=np.frombuffer(zlib.decompress(base64.b64decode(payload)),dtype=dtype)
            np.testing.assert_array_equal(value.reshape(meta['shape']),data+shift)

    def test_local_html(self):
        with tempfile.TemporaryDirectory() as d:
            page=Path(d)/'test.html'
            v.write(np.arange(24).reshape(4,3,2),(2,1,1),page)
            html=page.read_text()
            self.assertIn("connect-src 'none'",html)
            self.assertNotIn('@@',html)
            self.assertNotIn('Patient',html)
            self.assertNotIn(' src=',html)
            with self.assertRaises(FileExistsError):
                v.write(np.arange(24).reshape(4,3,2),(2,1,1),page)


if __name__=='__main__':
    unittest.main()
