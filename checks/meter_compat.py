"""Independent AS-101 synthetic receiver/validator contract. No external inputs."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import os
import stat
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import transfer_guard as guard
from meter_check import validate_meter

def burst(exc):
    yield b'abc'
    raise exc()

class MeterCompatibility(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src=Path(tmp.name)/'meter.json'
        self.out=tmp.name+'/out'

    def meter(self,**kw):
        return guard.Meter(str(self.src),**kw)

    def assert_valid(self,amount):
        raw=json.loads(self.src.read_text())
        self.assertEqual(validate_meter(raw,guard.CAP_BYTES,guard.LIMITS),amount)
        with self.meter() as m:
            self.assertEqual(m.spent,amount)
            return copy.deepcopy(m.state)

    def test_stale_temp_survives(self):
        stale=Path(str(self.src)+'.tmp')
        stale.write_bytes(b'earlier record')
        with self.meter() as meter:
            meter.receive('AB',1,'test',3,[b'abc'],self.out)
        self.assertEqual(stale.read_bytes(),b'earlier record')
        self.assertEqual(self.src.stat().st_mode & 0o777,0o600)
        self.assert_valid(3)

    def test_directory_sync_precedes_transport(self):
        consumed=[]
        original=os.fsync
        def sync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError('directory sync unavailable')
            original(fd)
        def chunks():
            consumed.append(True)
            yield b'abc'
        with self.meter() as meter, patch.object(guard.os,'fsync',side_effect=sync):
            with self.assertRaises(OSError):
                meter.receive('AB',1,'test',3,chunks(),self.out)
        self.assertEqual(consumed,[])
        self.assertFalse(Path(self.out).exists())
        self.assertEqual(self.assert_valid(3)['attempts'][0]['status'],'started')

    def test_custom_tolerance_and_setup_failure(self):
        with self.meter(tolerance=.1) as m:
            with self.assertRaises(TypeError):
                m.receive('AB',1,'test',100,None,self.out)
            with self.assertRaises(KeyboardInterrupt):
                m.receive('C',1,'next',100,burst(KeyboardInterrupt),self.out)
        with self.meter(tolerance=.1) as m:
            self.assertEqual(m.spent,110)
            self.assertEqual(m.resolve(),1)
        with self.assertRaises(guard.Refused):
            with self.meter():pass

    def test_nonzero_legacy_meter_and_limit_check(self):
        with self.meter() as m:
            m.receive("C",1,"synthetic",100,[b"z"*100],self.out)
        raw=self.assert_valid(100)
        for field,bad in [("received",99),("received",106),("sha256","wrong"),("series"," ")]:
            clone=copy.deepcopy(raw)
            clone["attempts"][0][field]=bad
            with self.assertRaises(ValueError):
                validate_meter(clone,guard.CAP_BYTES,guard.LIMITS)

    def test_failed_reopen_retry_and_rejection(self):
        with self.meter() as m:
            with self.assertRaises(ConnectionError):
                m.receive('AB',1,'synthetic',10,burst(ConnectionError),self.out)
        self.assert_valid(3)
        with self.meter() as m:
            m.receive('AB',1,'synthetic',10,[b'x'*10],self.out)
            m.reject('AB',1,'coverage')
        self.assert_valid(13)
        with self.meter() as m:
            with self.assertRaisesRegex(guard.Refused,'no replay'):
                m.admit('AB',1,'synthetic',10)

    def test_cancel_and_resume(self):
        with self.meter() as m:
            with self.assertRaises(KeyboardInterrupt):
                m.receive('C',1,'synthetic',100,burst(KeyboardInterrupt),self.out)
        self.assert_valid(105)
        with self.meter() as m:
            with self.assertRaises(guard.Refused):m.admit('AB',2,'next',10)
            self.assertEqual(m.resolve(),1)
            self.assertEqual(m.resolve(),0)
        self.assert_valid(105)

    def test_invalid_fields_block_open_and_do_not_change_bytes(self):
        with self.meter() as m:
            with self.assertRaises(ConnectionError):
                m.receive('AB',1,'synthetic',10,burst(ConnectionError),self.out)
        original=json.loads(self.src.read_text())
        for change in [dict(received=-1),dict(rank=False),dict(reason=[]),dict(ended=-1),
                       dict(pool='B'),dict(unexpected='CANARY'),dict(expected=0)]:
            raw=copy.deepcopy(original)
            raw['attempts'][0].update(change)
            self.src.write_text(json.dumps(raw))
            saved=self.src.read_bytes()
            with self.assertRaises(guard.Refused) as caught:
                with self.meter():pass
            self.assertNotIn('CANARY',str(caught.exception))
            self.assertEqual(self.src.read_bytes(),saved)

    def test_duplicate_keys_or_nonfinite_or_invalid_json(self):
        for raw in ['{"cap":2147483648,"attempts":[],"attempts":[]}', 'NaN','{"broken"', '[]']:
            self.src.write_text(raw)
            with self.assertRaises(guard.Refused):
                with self.meter():pass
            self.assertEqual(self.src.read_text(),raw)

    def test_failed_overrun_persisted_even_over_cap(self):
        with self.meter(cap=100) as m:
            with self.assertRaises(guard.Refused):
                m.receive('AB',1,'synthetic',90,[b'x'*112],self.out)
        self.assertEqual(json.loads(self.src.read_text())['attempts'][0]['received'],112)
        with self.assertRaises(guard.Refused):
            with self.meter(cap=100):pass

    def test_legacy_reason_optional_and_reservation_strict(self):
        with self.meter() as m:
            with self.assertRaises(ConnectionError):
                m.receive('AB',1,'synthetic',10,burst(ConnectionError),self.out)
        state=json.loads(self.src.read_text())
        del state['attempts'][0]['reason']
        self.assertEqual(validate_meter(state,guard.CAP_BYTES,guard.LIMITS),3)
        state['attempts'][0]['status']='started'
        with self.assertRaises(ValueError):validate_meter(state,guard.CAP_BYTES,guard.LIMITS)

if __name__=='__main__':unittest.main()
