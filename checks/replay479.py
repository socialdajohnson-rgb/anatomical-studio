"""Rebuild only exact hash-reviewed suites. Use replay479.sh to run them."""
import ast,hashlib,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def sha(data):
    return hashlib.sha256(data).hexdigest()

if not __debug__:
    raise RuntimeError('assertions required')
records=json.loads((root/'evidence/AS-479.json').read_text())
assert set(records)=={str(i) for i in range(430,476)}
if sys.argv[1]=='check':
    results=json.load(sys.stdin)
    assert results.keys()==records.keys()
    for k,r in results.items():
        assert r['checks']==records[k]['checks']>0 and not r['failures'] and not r['insensitive']
    print('PASS',len(records),'reviewed suites,',sum(r['checks'] for r in results.values()),'tests and PM controls')
    sys.exit()
src=Path(sys.argv[1]).resolve(strict=True)
assert src.parent==root/'runs' and not list(src.iterdir())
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
    edits={
        '435':[('mixed = ASYM_V + [[9, 9, 9]]','mixed = ASYM_V + [[0, 9, 0]]')],
        '441':[('_d(1).upper()',"'A' * 64")],
        '449':[('required[0].upper()',"'B' * 64")],
        '455':[('r.update(mask=same, mesh=same)',"r.update(mask=same, mesh=syn('shared-mesh'))"),
               ('r.update(build=edge, source=edge, grid=edge)','r.update(build=edge)')],
        '460':[("'a b', 'a_b'","'a b', 'a_'")],
        '467':[("'folder underscore', a_set(0, 'folder', 'dir_x1')","'trailing underscore', a_set(0, 'folder', 'dir_x1_')")],
        '475':[('len(set(digests.values())), 6','len(set(digests.values())), 9')]
    }
    for old,new in edits.get(k,[]):
        assert text.count(old)==1, (k,old)
        text=text.replace(old,new)
    assert sha(text.encode())==row['reviewed']
    (src/f'm{k}.py').write_text(text)
