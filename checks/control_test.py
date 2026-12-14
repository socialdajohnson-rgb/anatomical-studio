"""Exercise the dispatcher without starting or contacting a model."""
import json, subprocess, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agents'))
import control

class Guard(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old=control.ROOT
        control.ROOT=p=Path(self.tmp.name)
        def git(*args):subprocess.run(['git',*args],cwd=p,check=True,capture_output=True)
        git('init','-b','main')
        (p/'tasks').mkdir()
        for i in range(1,4):
            (p/f'tasks/AS-00{i}.txt').write_text('Worker: opus\nfixture\n')
        git('add','tasks')
        git('-c','user.name=Fixture','-c','user.email=test@invalid.example','commit','-m','fixture')
        self.called=[]
    def tearDown(self):control.ROOT=self.old
    def test_finish_once(self):
        control.guard('AS-001','opus',self.called.append)
        with self.assertRaises(SystemExit):control.guard('AS-001','opus',self.called.append)
        self.assertEqual(self.called,['AS-001'])
    def test_role_and_hash(self):
        with self.assertRaises(SystemExit):control.guard('AS-001','qwen',self.called.append)
        (control.ROOT/'tasks/AS-001.txt').write_text('Worker: opus\nmodified')
        with self.assertRaises(SystemExit):control.guard('AS-001','opus',self.called.append)
        self.assertFalse(self.called)
    def test_cutoff_and_busy(self):
        def fail(task):
            with self.assertRaises(SystemExit):control.guard('AS-002','opus',self.called.append)
            raise TimeoutError()
        with self.assertRaises(TimeoutError):control.guard('AS-001','opus',fail)
        receipt=json.loads((control.ROOT/'runs/AS-001/dispatch.json').read_text())
        self.assertEqual(receipt['status'],'interrupted-or-blocked')
        with self.assertRaises(SystemExit):control.guard('AS-001','opus',self.called.append)
        self.assertFalse(self.called)
if __name__=='__main__': unittest.main()
