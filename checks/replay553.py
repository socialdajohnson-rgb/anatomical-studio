"""Rebuild only exact hash-reviewed suites. Use replay553.sh to run them."""
import ast,hashlib,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def sha(data):
    return hashlib.sha256(data).hexdigest()

if not __debug__:
    raise RuntimeError('assertions required')
records=json.loads((root/'evidence/AS-553.json').read_text())
assert set(records)=={str(i) for i in range(480,515)}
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
    def change(old,new):
        global text
        assert text.count(old)==1,(k,old)
        text=text.replace(old,new)
    if k=='484':
        change('v >= 0 for v in offset','0 <= v <= 10000 for v in offset')
    if k=='491':
        change('bytes or bytearray (bytes are the stated JSON exception)','immutable bytes')
        change('bytes and bytearray with equal\n  content compare equal.', 'independent bytes with equal content compare equal.')
        change('type(value) not in (bytes, bytearray)','type(value) is not bytes')
        change("        got = reopen(self.base, alt)\n        self.assertEqual(got, [], f'bytearray vs bytes must compare by content: {got}')","        self._bad('bad_value_type', self.base, alt)")
        change('        reopen(alt, self.base)','        reopen(snap, self.base)')
        change('self.assertEqual({k: bytes(v) for k, v in alt.items()}, snap', 'self.assertEqual(snap, {k: bytes(v) for k, v in alt.items()}')
    if k=='499':
        start=text.index('        got = self.ok([2, 3, 4, 5], [DOMAIN, DOMAIN, LIST, DOMAIN])')
        end=text.index('        self.ok([2, 3, 3, 5]',start)
        text=text[:start]+"""        with self.assertRaises(ValueError):
            subject.axes([2,3,4,5],[DOMAIN,DOMAIN,LIST,DOMAIN])
        self.assertEqual(subject.axes([2,3,2,5],[DOMAIN,DOMAIN,LIST,DOMAIN]),[[2,3,5],2,2])
"""+text[end:]
    if k=='501':
        change("self.assertEqual(len(codes), 1, f'singular inputs should share one fixed code, got {len(codes)}')","self.assertEqual(codes, {'zero_axis','singular'})")
    if k=='504':
        change("{'left': 12, 'right': 9, 'third': 1}","{'left': 12, 'right': 9, 'third': 2}")
    if k=='510':
        change("('non-binary byte', sizes, 3, data[:-1] + b'\\x02'), ","")
        change("        self._rejects('huge axis',","        self.assertEqual(subjectB.split(sizes, 3, data[:-1]+bytes([2]))[2][-1], 2)\n        self._rejects('huge axis',")
    if k=='503':
        change('        e0, a0 = (copy.deepcopy(e), copy.deepcopy(a))',"""        def snapshot(d):
            if not isinstance(d,dict):
                return copy.deepcopy(d)
            return {k:memoryview(bytes(v)) if isinstance(v,memoryview) else copy.deepcopy(v) for k,v in d.items()}
        e0,a0=snapshot(e),snapshot(a)""")
    assert sha(text.encode())==row['reviewed']
    (src/f'm{k}.py').write_text(text)
manifest=json.loads((root/'evidence/AS-552.json').read_bytes())['files']
for name in ('Calibration.seg.nrrd','Edited.seg.nrrd','Overlap.seg.nrrd'):
    raw=(root/'runs/editable.0NOFkmM9'/name).read_bytes()
    assert sha(raw)==manifest[name]['sha256']
    (src/name).write_bytes(raw)
