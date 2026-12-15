"""AS-554 fixed release only. Stage in ignored private storage, never system paths."""
from pathlib import Path
import hashlib,os,tarfile
from collections import Counter

if not __debug__:
    raise RuntimeError('assertions required')
os.umask(0o077)
base=Path('private/as554')
assert base.resolve()==Path.cwd()/base
name='Slicer-5.12.4-linux-amd64'
archive=base/(name+'.tar.gz')
pin,file=Path('evidence/AS-554.sha512').read_text().split()
assert file==str(archive) and not archive.is_symlink() and archive.stat().st_size==498717156
with archive.open('rb') as stream:
    assert hashlib.file_digest(stream,'sha512').hexdigest()==pin
stage=base/'stage'
assert not (base/name).exists()
stage.mkdir()
root=(stage/name).resolve()
with tarfile.open(archive,mode='r:gz') as bundle:
    entries=bundle.getmembers()
    assert 0<len(entries)<200000
    size=sum(item.size for item in entries)
    assert 0<size<5*1024**3
    paths=set()
    links=set()
    for item in entries:
        p=Path(item.name)
        assert p.parts[0]==name and '..' not in p.parts and p not in paths
        paths.add(p)
        assert item.isfile() or item.isdir() or item.issym() or item.islnk()
        assert not item.mode & 0o6000
        if item.issym() or item.islnk():
            target=Path(item.linkname)
            assert not target.is_absolute()
            prefix=p.parent if item.issym() else Path()
            assert (stage/prefix/target).resolve().is_relative_to(root)
            links.add(p)
    assert not any(parent in links for path in paths for parent in path.parents)
    print('entries',len(entries),'bytes',size,'links',len(links),flush=True)
    bundle.extractall(stage,filter='data')
for link in links:
    assert (stage/link).resolve().is_relative_to(root)
assert (root/'Slicer').is_file()
root.rename(base/name)
