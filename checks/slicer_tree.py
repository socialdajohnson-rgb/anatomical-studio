"""Bind immutable application and dependency trees to the audited initial staging."""
import hashlib
from pathlib import Path

root=Path('private/as554')
result=hashlib.sha256()
for folder in ('Slicer-5.12.4-linux-amd64','libs'):
    base=root/folder
    if base.is_symlink() or not base.is_dir():
        raise ValueError('application tree missing')
    for path in sorted(base.rglob('*')):
        if path.is_symlink():
            value='L'+str(path.readlink())
        elif path.is_file():
            with path.open('rb') as f:
                value='F'+hashlib.file_digest(f,'sha256').hexdigest()
        elif path.is_dir():
            value='D'
        else:
            raise ValueError('unexpected object')
        result.update((str(path.relative_to(root))+'\0'+value+'\0').encode())
print(result.hexdigest())
