"""Offline first-tier dependency audit. No installer, network or inference."""
from email.parser import BytesParser
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import zipfile
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.tags import sys_tags
from packaging.utils import canonicalize_name,parse_wheel_filename
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'private/as274'
PREV = ROOT/'private/as237'
TORCH = 'torch-2.15.0+cpu-cp312-cp312-manylinux_2_28_x86_64.whl'
PIN = '0955c7e3446326293f48af18fad67872fa31dee5a36a87690eb9e5be8b465be3'


def guard(ok):
    if not ok:
        raise ValueError('unverified CPU candidate')


def constraints(rows):
    versions = {name:Version(row['version']) for name,row in rows.items()}
    pending = {}
    for row in rows.values():
        guard(SpecifierSet(row['python']).contains('.'.join(map(str,sys.version_info[:3]))))
        for text in row['requires']:
            req=Requirement(text)
            if req.marker and not req.marker.evaluate({'extra':''}):
                continue
            name=canonicalize_name(req.name)
            guard(not req.url and not req.extras)
            guard(not name.startswith(('nvidia-', 'cuda-', 'triton')))
            if name in versions:
                guard(versions[name] in req.specifier)
            else:
                pending.setdefault(name,set()).add(str(req.specifier))
    return {k:sorted(v) for k,v in sorted(pending.items())}


def report():
    rows={}
    supported=set(sys_tags())
    def add(filename,meta,size,digest,source,cached):
        name,version,_,tags=parse_wheel_filename(filename)
        guard(tags & supported and version==Version(meta['version']))
        guard(name==canonicalize_name(meta['name']) and name not in rows)
        guard(type(size) is int and size>0 and re.fullmatch('[0-9a-f]{64}',digest))
        rows[name]=dict(filename=filename,version=str(version),size=size,sha256=digest,
                        source=source,verified_local=cached,python=meta['requires_python'],
                        requires=meta['requires_dist'])
    for folder,doc in [(PREV,'release.json'),(DATA,'nnunet.json')]:
        payload=json.loads((folder/doc).read_bytes())
        item,=[x for x in payload['urls'] if x['packagetype']=='bdist_wheel' and x['yanked'] is False]
        url=urlsplit(item['url'])
        guard(url.scheme=='https' and url.netloc=='files.pythonhosted.org' and
              not url.query and not url.fragment and url.path.endswith('/'+item['filename']))
        digest=item['digests']['sha256']
        if folder==PREV:
            blob=(folder/item['filename']).read_bytes()
            guard(hashlib.sha256(blob).hexdigest()==digest and len(blob)==item['size'])
            with zipfile.ZipFile(folder/item['filename']) as z:
                member,=[n for n in z.namelist() if n.endswith('.dist-info/METADATA')]
                meta=BytesParser().parsebytes(z.read(member))
                guard(sorted(meta.get_all('Requires-Dist'))==sorted(payload['info']['requires_dist']))
        add(item['filename'],payload['info'],item['size'],digest,item['url'],folder==PREV)
    url='https://download-r2.pytorch.org/whl/cpu/'+TORCH.replace('+','%2B')
    line,=[s for s in (DATA/'cpu.html').read_text().splitlines() if f'href="{url}#sha256={PIN}"' in s]
    body=(DATA/'torch.metadata').read_bytes()
    guard('data-core-metadata="sha256='+hashlib.sha256(body).hexdigest()+'"' in line)
    meta=BytesParser().parsebytes(body)
    add(TORCH,dict(name=meta['Name'],version=meta['Version'],requires_python=meta['Requires-Python'],
                   requires_dist=meta.get_all('Requires-Dist')),int((DATA/'torch-size.txt').read_text()),PIN,url,False)
    pending=constraints(rows)
    for row in rows.values():
        del row['requires']
    charge=sum((DATA/name).stat().st_size for name in ('cpu.html','torch.metadata','nnunet.json'))
    return dict(stage='partial', setup_bytes_through_274=129739296+charge,
                remaining_bytes=6*1024**3-129739296-charge,
                new_root_wheel_bytes=sum(r['size'] for r in rows.values() if not r['verified_local']),
                selected=rows,unresolved=pending)


if __name__=='__main__':
    print(json.dumps(report(),sort_keys=True,indent=2))
