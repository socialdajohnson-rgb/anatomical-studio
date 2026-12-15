"""Rebuild only exact hash-reviewed suites. Use replay403.sh to run them."""
import ast,hashlib,json,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def sha(data):
    return hashlib.sha256(data).hexdigest()

if not __debug__:
    raise RuntimeError('assertions required')
records=json.loads((root/'evidence/AS-403.json').read_text())
prior=json.loads((root/'evidence/AS-364.json').read_text())['records']
assert set(records)=={str(i) for i in range(300,326)}
if sys.argv[1]=='check':
    results=json.load(sys.stdin)
    assert results.keys()==records.keys()
    for k,r in results.items():
        assert r['checks']==records[k]['checks']>0 and not r['failures'] and not r['insensitive']
    print('PASS',len(records),'reviewed suites,',sum(r['checks'] for r in results.values()),'tests and PM controls')
    sys.exit()
src=Path(sys.argv[1]).resolve(strict=True)
assert src.parent==root/'runs' and not list(src.iterdir())
for i in range(277,294):
    data=subprocess.check_output(['git','show',f'6624756:checks/batch364/src/m{i}.py'],cwd=root)
    assert sha(data)==prior[f'AS-{i}']['review_hash']
    (src/f'm{i}.py').write_bytes(data)
for k,row in records.items():
    job='AS-'+k
    receipt=json.loads((root/'evidence'/(job+'-opus.json')).read_bytes())
    assert receipt['task']==job and receipt['status']=='review' and receipt['tool_access'] is False
    assert receipt['models']==['claude-opus-5-5']
    assert sha((root/'tasks'/(job+'.txt')).read_bytes())==row['packet']==receipt['input_sha256']
    raw=(root/'runs'/job/'attempt-1/response.txt').read_bytes()
    assert sha(raw)==row['response']==receipt['response_sha256']
    text=raw.decode().strip()
    if text.startswith('```python'):
        text=text.split('```')[1][6:]
    tree=ast.parse(text)
    tree.body=[n for n in tree.body if not isinstance(n,ast.If)]
    text=ast.unparse(tree)+'\n'
    assert sha(text.encode())==row['normalized']
    if k=='319':
        assert text.count('[value * 4] * 2')==1
        text=text.replace('[value * 4] * 2','[value * 12] * 2')
    assert sha(text.encode())==row['reviewed']
    (src/f'm{k}.py').write_text(text)
