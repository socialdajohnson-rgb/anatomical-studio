"""Rebuild only exact hash-reviewed suites. Use replay477.sh to run them."""
import ast,hashlib,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def sha(data):
    return hashlib.sha256(data).hexdigest()

if not __debug__:
    raise RuntimeError('assertions required')
records=json.loads((root/'evidence/AS-477.json').read_text())
assert set(records)=={str(i) for i in range(404,429)}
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
    if k=='408':
        text=text[text.index(chr(96)*3+'python'):]
    if text.startswith('```python'):
        text=text.split('```')[1][6:]
    tree=ast.parse(text)
    tree.body=[n for n in tree.body if not isinstance(n,ast.If)]
    text=ast.unparse(tree)+'\n'
    assert sha(text.encode())==row['normalized']
    def change(before,after):
        global text
        assert text.count(before)==1, (k,before)
        text=text.replace(before,after)
    if k=='405':
        change("('n bool', True, [[0, 1, 2]], 'n_range')","('n bool', True, [[0, 1, 2]], 'vertices')")
    if k in ('408','410'):
        change('type(x) in (int, float) and math.isfinite(x)','type(x) is int or (type(x) is float and math.isfinite(x))')
    if k=='410':
        change('DEGENERATE_EPS = 1e-12','DEGENERATE_EPS = 0.0')
        change('math.sqrt(math.fsum((cx * cx, cy * cy, cz * cz)))','math.hypot(cx, cy, cz)')
    if k=='411':
        change('not math.isfinite(c) or abs(c) > COORD_LIMIT','abs(c) > COORD_LIMIT or not math.isfinite(c)')
        change('DEGENERATE_REL = 1e-12','DEGENERATE_REL = 0.0')
    if k=='412':
        old,=[ln for ln in text.splitlines() if 'nv, _ = (remap(' in ln]
        change(old,'        nv, _ = remap([[0.0, -10000, 10000.0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]], [-1, 2, 3])')
    if k=='413':
        change("'f 1/1 2 3'), 'line'","'f 1/1 2 3'), 'index'")
    if k=='423':
        change("'degenerate collinear', [4, 0, 0]","'degenerate collinear', [0, 4, 0]")
    if k=='425':
        change("                    self.assert_rejects(text, 'line %d", """                    if r == 4 and c == 0 and rep == 'v':
                        self.assertEqual(subject.parse(text), [[[0,0,0],[1,0,0],[0,1,0],[0,0,1],[1,2,3]],[[0,2,3]]])
                        continue
                    self.assert_rejects(text, 'line %d""")
    if k=='410':
        change("""- Faces with zero edge-length sum, or with q <= DEGENERATE_EPS (1e-12),
  are reported as exactly 0.0. This absorbs rounding noise on collinear
  input, but true slivers with q below 1e-12 also report 0.0.""","""- Zero edge-length sum or zero computed area yields zero quality.
  Extreme floating-point underflow can also yield zero.""")
    if k=='411':
        change("""- A face is degenerate if |e1 x e2| <= 1e-12 * |e1| * |e2| (near-collinear). This
  is a fixed relative tolerance, not exact arithmetic.""","""- Reject zero computed cross products. Floating point limits apply.""")
    assert sha(text.encode())==row['reviewed']
    (src/f'm{k}.py').write_text(text)
