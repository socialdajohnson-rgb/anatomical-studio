"""Additional independent regressions for the offline synthetic intake checks."""
import copy, json, pathlib, sys, tempfile, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'tools'))
import series_gate as gate
import transfer_guard as transfer

class Intake(unittest.TestCase):
    def test_malformed(self):
        rows=[dict(SeriesInstanceUID="TEST", SOPInstanceUID=f"SYN{i}", Modality="CT",
                   ImagePositionPatient=[0,0,i*2.5], ImageOrientationPatient=[1,0,0,0,1,0],
                   PixelSpacing=[.9,.9],Rows=16,Columns=16,PatientAge="030Y") for i in range(6)]
        self.assertTrue(gate.gate(rows,6)['ok'])
        self.assertFalse(gate.gate(rows[:1],1)['ok'])
        self.assertFalse(gate.gate(rows,6.)['ok'])
        self.assertFalse(gate.gate(rows,True)['ok'])
        for key,value in [('SeriesInstanceUID',''),('Rows',[]),('Columns',-4),('Columns',True),
            ('Rows','SECRET'),('SliceThickness','SECRET'),('PixelSpacing',[0,.9]),
            ('ImagePositionPatient',[10**800,4,6]),('FrameOfReferenceUID','SECRET'),('SOPInstanceUID',{})]:
            with self.subTest(field=key):
                trial=copy.deepcopy(rows)
                trial[1][key]=value
                original=copy.deepcopy(trial)
                result=gate.gate(trial,6)
                self.assertFalse(result['ok'])
                self.assertNotIn("SECRET",json.dumps(result,allow_nan=False))
                self.assertEqual(result,gate.gate(list(reversed(trial)),6))
                self.assertEqual(original,trial)

    def test_stream_ownership(self):
        with tempfile.TemporaryDirectory() as d:
            target=pathlib.Path(d)/'new'
            part=target.with_suffix('.part')
            part.write_bytes(b'preserve')
            with transfer.Meter(d+'/meter') as m:
                with self.assertRaises(transfer.Refused):
                    m.receive('AB',1,'a',4,[b'good'],str(target))
                self.assertEqual(part.read_bytes(),b'preserve')
                self.assertFalse(target.exists())

    def test_short_stream(self):
        with tempfile.TemporaryDirectory() as d:
            with transfer.Meter(d+'/meter') as m:
                for chunks in ([],[b'12']):
                    with self.assertRaises(transfer.Refused):
                        m.receive('AB',1,'a',4,chunks,d+'/out')
                    self.assertFalse(pathlib.Path(d+'/out').exists())
                self.assertEqual(m.spent,2)

    def test_interrupted_stream(self):
        def stop():
            yield b'a'
            raise KeyboardInterrupt()
        with tempfile.TemporaryDirectory() as d:
            with transfer.Meter(d+'/meter') as m:
                with self.assertRaises(KeyboardInterrupt):
                    m.receive('AB',1,'a',100,stop(),d+'/out')
            with transfer.Meter(d+'/meter') as m:
                self.assertEqual(m.spent,105)
                self.assertEqual(m.resolve(),1)
                self.assertFalse(pathlib.Path(d+'/out').exists())

if __name__=='__main__':
    unittest.main()
