"""Read-only audit of the pinned segmentation archive. Never import the payload."""
import base64
import csv
from email.parser import BytesParser
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path, PurePosixPath
import stat
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'private/as237'
WHEEL = 'totalsegmentator-2.18.0-py3-none-any.whl'
PIN = '6bc8721786925bfd972bc772a530ff651a1254e0737be47d15cb938ac2dd339a'
META = 'totalsegmentator-2.18.0.dist-info/'


class Release(unittest.TestCase):
    def test_receipts(self):
        for name, size in [('release.json',3356),(WHEEL,1902134)]:
            path = BASE / name
            self.assertEqual(path.resolve(),path)
            self.assertEqual(path.stat().st_size,size)
            lines = (BASE/(name+'.attempt')).read_text().splitlines()
            self.assertEqual(len(lines),2)
            self.assertEqual(json.loads(lines[1]),dict(received=size,complete=True))
        doc = json.loads((BASE/'release.json').read_bytes())
        item, = [x for x in doc['urls'] if x['filename']==WHEEL]
        self.assertEqual(item['digests']['sha256'],PIN)
        self.assertIs(item['yanked'],False)
        self.assertEqual(item['size'],1902134)

    def test_archive(self):
        self.assertEqual(sha256((BASE/WHEEL).read_bytes()).hexdigest(),PIN)
        with zipfile.ZipFile(BASE/WHEEL) as z:
            names = z.namelist()
            self.assertEqual(len(names),116)
            self.assertEqual(len(set(names)),116)
            self.assertEqual(sum(r.file_size for r in z.infolist()),4752340)
            for entry in z.infolist():
                p = PurePosixPath(entry.filename)
                self.assertFalse(p.is_absolute() or '..' in p.parts or '\\' in entry.filename)
                self.assertNotIn(p.suffix.lower(),('.pth','.so','.exe','.dll'))
                self.assertFalse(stat.S_ISLNK(entry.external_attr>>16))
            seen=set()
            for name,digest,size in csv.reader(StringIO(z.read(META+'RECORD').decode())):
                self.assertNotIn(name,seen)
                seen.add(name)
                if name==META+'RECORD':
                    self.assertEqual((digest,size),('',''))
                    continue
                raw = z.read(name)
                self.assertEqual(str(len(raw)),size)
                self.assertEqual('sha256='+base64.urlsafe_b64encode(sha256(raw).digest()).decode().rstrip('='),digest)
            self.assertEqual(set(names),seen)
            meta = BytesParser().parsebytes(z.read(META+'METADATA'))
            self.assertEqual(meta['Version'],'2.18.0')
            self.assertEqual(meta['Name'].lower(),'totalsegmentator')
            deps = meta.get_all('Requires-Dist')
            self.assertEqual(len([s for s in deps if ';' not in s]),23)
            self.assertIn('torch>=2.1.2',deps)
            self.assertIn('nnunetv2>=2.3.1',deps)

if __name__=='__main__':
    unittest.main()
