"""AS-127. Private pinned metadata, synthetic geometry, no scan reads or downloads."""
import copy
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import pilot_preflight as p
from series_gate_test import series
from transfer_guard import Meter


def fixture(slot='A',history=()):
    record,_=p.ab_member(slot,list(history))
    h=series(n=record['images'])
    for item in h:
        item.pop('PatientAge')
        item.update(PatientID=record['subject'],StudyInstanceUID=record['study'],
                    SeriesInstanceUID=record['series'],FrameOfReferenceUID='4.3.2.1')
    return h


class Source(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=fixture()

    def test_cohort_is_explicit_and_input_preserved(self):
        h=copy.deepcopy(self.base)
        self.assertFalse(p.gate(h,len(h))['ok'])
        self.assertEqual(p.check_ab_headers('A',[],h),'tcia_pancreas_ct_v2_cohort')
        self.assertTrue(h==self.base)
        h.reverse()
        self.assertEqual(p.check_ab_headers('A',[],h),'tcia_pancreas_ct_v2_cohort')

    def test_second_member_only_after_first(self):
        hist=[dict(slot='A',rank=1,outcome='accepted')]
        h=fixture('B',hist)
        self.assertEqual(p.check_ab_headers('B',hist,h),'tcia_pancreas_ct_v2_cohort')
        for slot,history in [('B',[]),('A',[]),('C',hist),('A',hist)]:
            with self.assertRaises(p.Refused):
                p.check_ab_headers(slot,history,h)

    def test_no_incomplete_or_conflicting_evidence(self):
        for field,bad in [('PatientID','other'),('StudyInstanceUID','4.7'),('SeriesInstanceUID','4.9'),
                          ('SOPInstanceUID','9.7.2.0'),('FrameOfReferenceUID','4.2'),
                          ('ImageType',['LOCALIZER']),('ImagePositionPatient',[9,8,7]),
                          ('PatientAge','040Y'),('PatientAge',None),('PatientAge','')]:
            h=copy.deepcopy(self.base)
            h[1][field]=bad
            with self.subTest(field=field),self.assertRaises(p.Refused):
                p.check_ab_headers('A',[],h)
        with self.assertRaises(p.Refused):
            p.check_ab_headers('A',[],self.base[:-1])

    def test_individual_header_takes_precedence(self):
        for age in ('018Y','076Y','017Y','077Y','000Y','UNK','',None):
            h=[dict(row,PatientAge=age) for row in self.base]
            if age in ('018Y','076Y'):
                self.assertEqual(p.check_ab_headers('A',[],h),'individual_header')
            else:
                with self.assertRaises(p.Refused):
                    p.check_ab_headers('A',[],h)
        h=[dict(row,PatientAge='018Y') for row in self.base]
        h[2]['PatientAge']='216M'
        with self.assertRaises(p.Refused):
            p.check_ab_headers('A',[],h)

    def test_tampered_sources(self):
        for digest in ('INDEX_SHA','ORDER_SHA','FIRST_SHA'):
            with patch.object(p,digest,'0'*64), self.assertRaisesRegex(p.Refused,'source_hash'):
                p.first_manifest()


class Manifest(unittest.TestCase):
    def test_exact_catalog_size_and_admission_only(self):
        entries=p.first_manifest()
        self.assertEqual(len(entries),251)
        total=sum(row[1] for row in entries)
        self.assertEqual(total,131902788)
        with tempfile.TemporaryDirectory() as tmp:
            with Meter(str(Path(tmp)/'mock'),tolerance=0) as meter:
                self.assertEqual(meter.admit('AB',1,'mock',total),total)
                self.assertEqual(meter.spent,0)
                self.assertFalse(meter.state['attempts'])

    def test_negative_listings(self):
        raw=p.FIRST.read_bytes()
        record,prefix=p.ab_member('A',[])
        entries=p.first_manifest()
        key,size,tag=entries[0]
        for old,new in [('false','true'),('idc-open-data','other'),(key,entries[1][0]),
                        (key,'../unexpected.dcm'),(str(size),str(size+1)),(tag.strip(chr(34)),'bad'),
                        ('<KeyCount>251','<KeyCount>250'),('<Prefix>','<Prefix>other/')]:
            altered=raw.replace(old.encode(),new.encode(),1)
            self.assertTrue(raw!=altered)
            with self.assertRaises(p.Refused):
                p.objects(altered,prefix,record['images'],record['bytes'])
        for bad in (raw[:300],b'<!DOCTYPE bad>'+raw,raw*10):
            with self.assertRaises(p.Refused):
                p.objects(bad,prefix,record['images'],record['bytes'])


if __name__=='__main__':
    unittest.main()
