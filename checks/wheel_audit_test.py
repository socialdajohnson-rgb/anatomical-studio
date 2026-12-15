import json
from pathlib import Path
import stat
import sys
import unittest
from zipfile import ZipInfo
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from wheel_audit import audit,member_path


class Staging(unittest.TestCase):
    def test_names(self):
        for name in ('../x','x/../y','/x','x//y','x\\y','file:other','x\x00y'):
            with self.assertRaises(ValueError):
                member_path(ZipInfo(name))
        self.assertEqual(member_path(ZipInfo('pkg/util.py')),'pkg/util.py')

    def test_types(self):
        for key,value in [('external_attr',stat.S_IFLNK<<16),('flag_bits',1),('file_size',2**31)]:
            entry=ZipInfo('payload')
            setattr(entry,key,value)
            with self.assertRaises(ValueError):
                member_path(entry)

    def test_archive_receipts(self):
        report=audit()
        self.assertEqual(report,json.loads((ROOT/'evidence/AS-326.json').read_bytes()))
        self.assertEqual(len(report['packages']),114)
        self.assertEqual({n:r['hooks'] for n,r in report['packages'].items() if r['hooks']},
                         {'setuptools':['distutils-precedence.pth']})
        self.assertTrue(all(r['license_files']>0 for r in report['packages'].values()))


if __name__=='__main__':
    unittest.main()
