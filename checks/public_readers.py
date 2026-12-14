"""AS-126 offline checks on pinned public metadata and a generated DICOM object.

Run .venv/meta/bin/python -I checks/public_readers.py from the primary checkout.
Print counts only. Never treat catalog membership as approval of a scan.
"""
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest

import duckdb
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT/'private/as126/index.parquet'
ORDER = ROOT/'private/as009/candidate-order.json'
RULES = {
    'AB': ('pancreas_ct', '10.7937/k9/tcia.2016.tnb1kqbu', 'CC BY 3.0', 80, 80),
    'C': ('fdg_pet_ct_lesions', '10.7937/gkr0-xv29', 'CC BY 4.0', 1014, 764),
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def match(row, candidate):
    study, subject, count, mb = row
    return (study == candidate['study'] and subject == candidate['subject']
            and count == candidate['images']
            and Decimal(str(mb))*1_000_000 == candidate['bytes'])


class Readers(unittest.TestCase):
    def test_environment(self):
        self.assertEqual(Path(sys.prefix),ROOT/'.venv/meta')
        self.assertEqual(sys.flags.isolated,1)
        self.assertEqual((pydicom.__version__,duckdb.__version__),('3.0.2','2.0.1'))

    def test_synthetic_header(self):
        ds = Dataset()
        ds.file_meta = FileMetaDataset()
        ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds.SOPClassUID = CTImageStorage
        ds.SOPInstanceUID = '2.25.1234567'
        ds.Modality = 'CT'
        ds.SeriesInstanceUID = '2.25.456789'
        ds.PatientName = 'Synthetic^Canary'
        ds.BitsAllocated = 16
        ds.Rows = ds.Columns = 1
        ds.PixelData = b'\0\0'
        buf = io.BytesIO()
        pydicom.dcmwrite(buf,ds,enforce_file_format=True)
        buf.seek(0)
        header = pydicom.dcmread(buf,stop_before_pixels=True,force=False,
                                 specific_tags=['Modality','SeriesInstanceUID'])
        self.assertEqual(header.Modality, 'CT')
        self.assertEqual(header.SeriesInstanceUID,ds.SeriesInstanceUID)
        self.assertNotIn('PatientName',header)
        self.assertNotIn('PixelData',header)
        with self.assertRaises(pydicom.errors.InvalidDicomError):
            pydicom.dcmread(io.BytesIO(b'invalid'),force=False,stop_before_pixels=True)

    def test_mismatches(self):
        sample=dict(study='one',subject='two',images=40,bytes=43112223)
        valid=['one','two',40,43.112223]
        self.assertTrue(match(valid,sample))
        for idx,bad in enumerate(['other','other',41,43.112224]):
            trial=valid.copy()
            trial[idx]=bad
            self.assertFalse(match(trial,sample))

    def test_public_index(self):
        self.assertEqual(digest(INDEX),'de495d7ee3fe167e9bb802337553f3542415bdf8e617719da9261ea4aa32c59b')
        self.assertEqual(digest(ORDER),'52fec4167fb5d56ba60db78241449ef7cdcc8fa0162907f97d6ad839ae132f38')
        pools=json.loads(ORDER.read_bytes())['pools']
        with duckdb.connect(':memory:',config={'threads':'2','memory_limit':'512MB',
                'autoload_known_extensions':'false','autoinstall_known_extensions':'false'}) as db:
            for pool,(collection,doi,license_name,total,size) in RULES.items():
                rows=db.execute("""
                    SELECT SeriesInstanceUID, StudyInstanceUID, PatientID, instanceCount,
                           series_size_MB, PatientAge IS NOT NULL
                    FROM read_parquet(?)
                    WHERE collection_id=? AND Modality='CT' AND source_DOI=?
                      AND license_short_name=? AND analysis_result_id IS NULL
                      AND aws_bucket='idc-open-data'
                    """,[str(INDEX),collection,doi,license_name]).fetchall()
                self.assertEqual(len(rows),total)
                lookup={row[0]:row[1:] for row in rows}
                self.assertEqual(len(lookup),total)
                self.assertEqual(len(pools[pool]),size)
                present=0
                for rank,candidate in enumerate(pools[pool],1):
                    self.assertEqual(candidate['rank'],rank)
                    record=lookup.get(candidate['series'])
                    self.assertTrue(record is not None and match(record[:4],candidate),
                                    f'{pool} catalog mismatch at rank {rank}')
                    present+=int(record[4])
                print(f'{pool} matched {size}/{size}, age field present {present}/{size}')


if __name__=='__main__':
    unittest.main()
