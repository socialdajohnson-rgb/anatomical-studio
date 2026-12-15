"""Reconstruct runtime dependencies from pinned PyPI evidence, entirely offline."""
from email.parser import BytesParser
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys
import unittest
from urllib.parse import unquote, urlsplit
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.tags import sys_tags
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT/'private/as276/cache'
DATA = json.loads((ROOT/'evidence/AS-276.json').read_bytes())
BASE = json.loads((ROOT/'evidence/AS-274.json').read_bytes())
PINS = DATA['selected']


def payload(filename):
    path = CACHE/filename
    data = path.read_bytes()
    receipt = json.loads((CACHE/(filename+'.log')).read_text().splitlines()[-1])
    if sha256(data).hexdigest()!=receipt['hash']:
        raise ValueError('metadata mismatch')
    return gzip.decompress(data) if receipt['encoding']=='gzip' else data


class Closure(unittest.TestCase):
    def test_meter(self):
        total=0
        for log in CACHE.glob('*.log'):
            first,last=map(json.loads,log.read_text().splitlines())
            raw=log.with_suffix('').read_bytes()
            self.assertEqual(len(raw),first['reserved'])
            self.assertEqual(sha256(raw).hexdigest(),last['hash'])
            total+=len(raw)
        self.assertEqual(total,DATA['charge'])
        self.assertLess(total,32*1024**2)
        self.assertEqual(total+BASE['setup_bytes_through_274'],143095076)
        self.assertEqual(sum(r['size'] for r in PINS.values() if not r['verified_local']),625745266)

    def test_sources(self):
        tags=set(sys_tags())
        lines=[]
        for name,pin in PINS.items():
            with self.subTest(name=name):
                wheel=pin['filename']
                project,version,_,wheel_tags=parse_wheel_filename(wheel)
                self.assertEqual(project,name)
                self.assertEqual(str(version),pin['version'])
                self.assertTrue(wheel_tags & tags)
                self.assertFalse(version.is_prerelease)
                url=urlsplit(pin['source'])
                self.assertEqual(url.scheme,'https')
                self.assertEqual(url.netloc,'download-r2.pytorch.org' if name=='torch' else 'files.pythonhosted.org')
                self.assertFalse(url.query or url.fragment)
                self.assertEqual(unquote(url.path.rsplit('/',1)[-1]),wheel)
                digest=pin['sha256']
                self.assertRegex(digest,r'^[a-f0-9]{64}$')
                lines.append(f'{name}=={version} --hash=sha256:{digest}')
                if name in BASE['selected']:
                    self.assertEqual(pin,BASE['selected'][name])
                elif name=='numpy':
                    self.assertEqual(sha256((ROOT/'private/as231'/wheel).read_bytes()).hexdigest(),digest)
                else:
                    idx=json.loads(payload(name+'.idx'))
                    row,=[r for r in idx['files'] if r['filename']==wheel]
                    self.assertEqual((row['size'],row['url'],row['hashes']['sha256']),
                                     (pin['size'],pin['source'],digest))
                    self.assertIs(row.get('yanked',False),False)
                    raw=payload(name+'-'+digest[:12]+'.meta')
                    self.assertEqual(sha256(raw).hexdigest(),row['core-metadata']['sha256'])
                    meta=BytesParser().parsebytes(raw)
                    self.assertEqual(canonicalize_name(meta['Name']),name)
                    self.assertEqual(Version(meta['Version']),version)
                    self.assertIn('.'.join(map(str,sys.version_info[:3])),SpecifierSet(meta['Requires-Python'] or ''))
        self.assertEqual(lines,(ROOT/'plan/cpu-candidates.lock').read_text().splitlines())
        self.assertEqual({n for n,p in PINS.items() if p['verified_local']},{'numpy','totalsegmentator'})

    def test_reachable(self):
        self.assertFalse(DATA['errors'] or DATA['pending'])
        pending=[(name,'',SpecifierSet(s)) for name,values in BASE['unresolved'].items() for s in values]
        seen=set()
        while pending:
            name,extra,spec=pending.pop()
            entry=PINS[name]
            self.assertIn(entry['version'],spec)
            if (name,extra) in seen:continue
            seen.add((name,extra))
            if name in BASE['selected']:
                self.assertFalse(extra)
                continue
            if name=='numpy':
                reqs=json.loads((ROOT/'private/as231/numpy.json').read_bytes())['info']['requires_dist'] or []
            else:
                raw=payload(name+'-'+entry['sha256'][:12]+'.meta')
                meta=BytesParser().parsebytes(raw)
                if extra:self.assertIn(extra,meta.get_all('Provides-Extra',[]))
                reqs=meta.get_all('Requires-Dist',[])
            for text in reqs:
                req=Requirement(text)
                if req.marker and not req.marker.evaluate({'extra':extra}):continue
                self.assertIsNone(req.url)
                for flag in {''}|req.extras:
                    pending.append((canonicalize_name(req.name),flag,req.specifier))
        self.assertEqual({n for n,_ in seen}|set(BASE['selected']),set(PINS))
        self.assertIn(('httpx','http2'),seen)
        self.assertIn(('h2',''),seen)
        self.assertFalse(any(k.startswith(('cuda-','nvidia-','triton')) for k in PINS))


if __name__=='__main__':
    unittest.main()
