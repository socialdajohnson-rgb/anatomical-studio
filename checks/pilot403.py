"""Local, read-only AS-366 review receipt and pinned B prerequisite check."""
import hashlib
import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
import pilot_preflight as p
from coverage_flags import coverage

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def verify():
    if not __debug__:
        raise RuntimeError('assertions required')
    a=root/'private/pilot'
    b=root/'private/as366'
    rec=json.loads((b/'receipt.json').read_bytes())
    old=a/'A1-AS275-observations-01.json'
    assert rec['scored'] is False and digest(old)==rec['observations']
    answers=json.loads(old.read_bytes())
    assert digest(a/'A1-review.html')==rec['viewer']==answers['viewer_sha256']
    assert digest(a/'A1-review.json')==answers['receipt_sha256']
    assert digest(b/'spleen.html')==rec['page']
    assert digest(root/'plan/seg-cpu.lock')==rec['lock']
    assert digest(root/'evidence/AS-327-models.sha256')==rec['weights']
    assert coverage('A',answers['observations'])['state']==answers['state']=='pending'
    try:
        p.ab_member('B',[])
    except p.Refused as err:
        assert err.args==('order',)
    else:
        raise AssertionError('B admitted before A')
    print('PASS historical A1 review pending, B refused on empty selection history')

if __name__=='__main__':
    verify()
