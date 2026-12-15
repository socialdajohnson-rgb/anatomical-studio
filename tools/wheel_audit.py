"""Offline CPU wheel audit. Reads archives without importing or extracting them."""
import base64
import csv
from email.parser import BytesParser
from email import policy
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import stat
import zipfile
from packaging.utils import canonicalize_name
from packaging.version import Version

ROOT=Path(__file__).resolve().parents[1]
STAGE=ROOT/'private/as326'
LIMIT=4*1024**3


def require(ok):
    if not ok:
        raise ValueError('invalid wheel evidence')


def member_path(entry):
    name=entry.filename
    path=PurePosixPath(name)
    require(name and not path.is_absolute() and '..' not in path.parts and
            str(path)==name.rstrip('/') and entry.orig_filename==name and
            not any(c in name for c in ('\\',':','\x00','\r','\n')))
    mode=stat.S_IFMT(entry.external_attr >> 16)
    require(mode in (0,stat.S_IFDIR if entry.is_dir() else stat.S_IFREG))
    require(not entry.flag_bits & 1 and entry.file_size<=1024**3)
    return name


def check_archive(whl,name,pin,remaining):
    require(whl.is_file() and not whl.is_symlink() and whl.stat().st_size==pin['size'])
    with whl.open('rb') as stream:
        require(hashlib.file_digest(stream,'sha256').hexdigest()==pin['sha256'])
    with zipfile.ZipFile(whl) as z:
        info=z.infolist()
        size=sum(e.file_size for e in info)
        require(0<size<=remaining and len(info)<100000)
        names={member_path(e) for e in info}
        require(len(names)==len(info))
        files={e.filename for e in info if not e.is_dir()}
        record,=[n for n in files if n.endswith('.dist-info/RECORD') and n.count('/')==1]
        metadata=record[:-6]+'METADATA'
        require(z.getinfo(record).file_size < 16*1024**2 and z.getinfo(metadata).file_size < 4*1024**2)
        meta=BytesParser(policy=policy.default).parsebytes(z.read(metadata))
        require(canonicalize_name(meta['Name'])==name and Version(meta['Version'])==Version(pin['version']))
        if name not in ('numpy','totalsegmentator','nnunetv2'):
            sidecar=(ROOT/'private/as274/torch.metadata' if name=='torch' else
                     ROOT/'private/as276/cache'/(name+'-'+pin['sha256'][:12]+'.meta'))
            require(sidecar.read_bytes()==z.read(metadata))
        else:
            release={'numpy':'as231/numpy.json','totalsegmentator':'as237/release.json',
                     'nnunetv2':'as274/nnunet.json'}[name]
            deps=json.loads((ROOT/'private'/release).read_bytes())['info']['requires_dist']
            require(sorted(meta.get_all('Requires-Dist',[]))==sorted(deps or []))
        seen=set()
        for key,digest,count in csv.reader(io.StringIO(z.read(record).decode('utf8'))):
            require(key in files and key not in seen)
            seen.add(key)
            if key==record:
                require(not digest and not count)
                continue
            require(str(z.getinfo(key).file_size)==count)
            with z.open(key) as f:
                sha=hashlib.file_digest(f,'sha256').digest()
            require(digest=='sha256='+base64.urlsafe_b64encode(sha).decode().rstrip('='))
        require(seen==files)
        hooks=sorted(n for n in files if n.endswith(('.pth','/sitecustomize.py','/usercustomize.py')) or
                     n in ('sitecustomize.py','usercustomize.py'))
        return dict(files=len(files),expanded=size,hooks=hooks,
                    license=meta.get('License-Expression') or (meta.get('License') or '')[:60],
                    license_files=sum('LICENSE' in n.upper() or 'COPYING' in n.upper() for n in files))


def audit():
    pins=json.loads((ROOT/'evidence/AS-276.json').read_bytes())['selected']
    result={}
    spent=expanded=0
    for name,pin in pins.items():
        first,last=map(json.loads,(STAGE/'receipts'/(name+'.jsonl')).read_text().splitlines())
        charge=0 if pin['verified_local'] else pin['size']
        require(first==dict(reserved=charge) and last==dict(received=charge,verified=True))
        spent+=charge
        try:
            item=check_archive(STAGE/'wheels'/pin['filename'],name,pin,LIMIT-expanded)
        except Exception as exc:
            raise ValueError('review '+name) from exc
        expanded+=item['expanded']
        result[name]=item
    require(spent==625745266 and set(p.name for p in (STAGE/'wheels').iterdir())==
            {pin['filename'] for pin in pins.values()})
    return dict(transfer=spent,expanded=expanded,packages=result)


if __name__=='__main__':
    print(json.dumps(audit(),sort_keys=True,indent=2))
