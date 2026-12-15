"""Read-only AS-032 triage. Never import, compile or run Opus submissions."""
import ast
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import sys

import return_to_studio as relay

TARGETS = [26,*range(16,26),*range(27,32)]
PRIORITY = [26,16,17,18,27,28,29,19,20,30,21,22,23,24,25,31]
ROOT = relay.ROOT

def check(ok):
    if not ok:
        raise ValueError("invalid artifact")

def pairs(items):
    obj=dict(items)
    check(len(obj)==len(items))
    return obj

def parse(raw):
    check(len(raw)<=160000)
    obj=json.loads(raw,object_pairs_hook=pairs)
    def visit(x,depth):
        check(depth<=18)
        if type(x) is float:
            check(math.isfinite(x))
        if type(x) in (list,dict):
            for child in x.values() if isinstance(x,dict) else x:
                visit(child,depth+1)
    visit(obj,0)
    return obj

def replace(args, pointer, value):
    check(re.fullmatch(r"(/[a-zA-Z_0-9-]+){1,14}",pointer))
    keys=pointer[1:].split('/')
    cur=args
    for n,key in enumerate(keys):
        check(type(cur) in [dict,list])
        if type(cur) is list:
            check(key.isascii() and key.isdigit())
            key=int(key)
        else:
            check(key in cur)
        if n==len(keys)-1:
            cur[key] # existing arguments only
            cur[key]=copy.deepcopy(value)
        else:
            cur=cur[key]

def examples(doc,target):
    check(doc['target']==target and type(doc['cases']) is list and 1<=len(doc['cases'])<=32)
    seen=set()
    for c in doc['cases']:
        check(re.fullmatch('[a-z0-9-]{1,96}',c['name']) and c['name'] not in seen)
        seen.add(c['name'])
        if target=='AS-026':
            check(set(c)=={'name','args','expect'})
            args=copy.deepcopy(c['args'])
            check(len(args)==3 and (type(c['expect']) is int or c['expect']=='error'))
        else:
            check(set(c)=={'name','set','expect'} and len(c['set'])<=2)
            args=copy.deepcopy(doc['base'])
            for path,v in c['set'].items():
                replace(args,path,v)
        check(type(args) is list and 1<=len(args)<=6)
        yield c['name'],args,c['expect']

def review(doc,target):
    check(set(doc)=={'target','verdict','checks','findings'} and doc['target']==target)
    check(doc['verdict'] in ('clear','revise','clarify'))
    check(type(doc['findings']) is list and len(doc['findings'])<=3)
    check((doc['verdict']=='clear') == (not doc['findings']))
    check(type(doc['checks']) is list and 4<=len(doc['checks'])<=7)
    check(all(type(x) is str and 0<len(x)<=150 for x in doc['checks']))
    for f in doc['findings']:
        check(set(f)=={'function','issue','repro','fix'})
        check(all(type(x) is str and 0<len(x)<=250 for x in f.values()))
    return doc['verdict']

def test_source(raw, integration=False):
    tree=ast.parse(raw)
    count=0
    allowed={'unittest','itertools','math','collections','copy','hashlib','random','json','fractions'}
    if integration: allowed.add('io')
    for n in ast.walk(tree):
        if isinstance(n,ast.Import):
            check(all(a.name in allowed for a in n.names))
        elif isinstance(n,ast.ImportFrom):
            check(not n.level and n.module in allowed)
        elif isinstance(n,ast.FunctionDef) and n.name.startswith("test_"):
            count+=1
    check(count>0)
    return f'{count} tests (unrun)'

def load(job):
    p=ROOT/'tasks'/(job+'.txt')
    state=relay.result(job,relay.digest(p))
    if state not in ('review','reviewed'):
        return state,None
    path=ROOT/'runs'/job/'attempt-1/response.txt'
    check(path.stat().st_size<=160000)
    raw=path.read_bytes()
    check(hashlib.sha256(raw).hexdigest()==relay.read(path.with_name('receipt.json'))['response_sha256'])
    return state,raw

# Manual decisions only apply to the exact, receipt-verified advisory (AS-124).
DECISIONS = {
    ('AS-051', 'AS-017'): ('7e3f208a1ad0796541b083569c93a32b4d873b933642c438695b1bc81fed397b', 'resolved ASCII policy'),
    ('AS-052', 'AS-018'): ('9547fd970a29f92561daab9c2c17b2fb49c426258ba0c41acc8c2c864f32fd86', 'report rejected'),
    ('AS-056', 'AS-019'): ('2a7a2bb2bd09e296a38e83b9861220eee778f66c544a1ed6055a10b8c4e6e6f5', 'replaced by AS-102'),
    ('AS-057', 'AS-020'): ('14d25de7c02b52425f0bcd07bf12385fd57b2164dc84e65a586a85d82084d053', 'replaced by AS-104'),
    ('AS-060', 'AS-022'): ('271505b311ef27394ecc734576740347e4549ce4c6b77b1d1fa1371fcf632364', 'replaced by AS-103'),
    ('AS-064', 'AS-031'): ('8792f9bc6bfc87fa20a4e9201d70d4dff4f4b2ddaff8c17f4bc53b95c5eddbb3', 'prior freeze required'),
}

def advisory(job, target, state, raw):
    decision = DECISIONS.get((job, target))
    if state == 'reviewed' and decision and hashlib.sha256(raw).hexdigest() == decision[0]:
        return decision[1]
    return review(parse(raw), target)

def suite_state(state, raw, integration=False):
    result = test_source(raw, integration)
    return result.replace('(unrun)', '(reviewed)') if state == 'reviewed' else result

def summary():
    rows=[]
    for n in PRIORITY:
        target=f'AS-{n:03}'
        cols=[target]
        for jobno in (n,33+TARGETS.index(n),49+PRIORITY.index(n),65+TARGETS.index(n)):
            job=f'AS-{jobno:03}'
            try:
                state,raw=load(job)
                outcome=state
                if raw is not None:
                    if 33<=jobno<=48:
                        outcome=f'{len(list(examples(parse(raw),target)))} examples'
                    elif 49<=jobno<=64:
                        outcome=advisory(job,target,state,raw)
                    elif 65<=jobno<=80:
                        outcome=suite_state(state,raw)
            except (KeyError,TypeError,ValueError,AttributeError,SyntaxError,RecursionError,OSError,IndexError):
                outcome='inspect'
            cols.append(f'{jobno:03} {outcome}')
        rows.append(cols)
    return sorted(rows,key=lambda row:0 if any(c.endswith(('inspect','revise','clarify')) for c in row) else 1)

def integrations():
    result={}
    for i in (*range(81,101), *range(129,159)):
        try:
            state,raw=load(f'AS-{i:03}')
            result[i]=suite_state(state,raw,True) if raw is not None else state
        except (KeyError,TypeError,ValueError,AttributeError,SyntaxError,RecursionError,OSError,IndexError):
            result[i]='inspect'
    return result

def brief():
    rows=summary()
    integrated=integrations()
    bad=[row[0] for row in rows if any(c.endswith(('inspect','revise','clarify')) for c in row)]
    bad.extend(f'AS-{n:03}' for n,v in integrated.items() if v=='inspect')
    vectors=sum(int(row[2].split()[1]) for row in rows if row[2].endswith('examples'))
    live=relay.report(relay.manifest())
    bad.extend(k for k,v in live.items() if v=='inspect' and k not in bad)
    print('Waiting',list(live.values()).count('queued'),'| Working',','.join(k for k,v in live.items() if v=='working') or 'none')
    print('Draft groups',len(rows),'| Parsed examples',vectors,'| Integration suites delivered',sum(' tests (' in v for v in integrated.values()))
    print('Review flags',', '.join(bad) or 'none reported so far')
    print('Meter compatibility checked in AS-101 and AS-127. Apply the acquisition checks in plan/cases.md.')
    if '--brief' not in sys.argv:
        print("Draft | Candidate | Examples | Opus review | Property tests")
        for row in rows:
            print(" | ".join(row))
        for i,v in integrated.items():
            if v not in ('working','queued'): print(f'AS-{i:03} integration: {v}')
    print("Triage only. Generated examples and same-model opinions are not acceptance evidence.")

if __name__=='__main__':
    brief()
