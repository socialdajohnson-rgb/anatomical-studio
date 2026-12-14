"""Run one approved, text-only Opus work order. Quarantine output for review."""
import hashlib, json, os, re, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MODEL = 'claude-opus-5-5'
def invoke(task):
    if not re.fullmatch(r'AS-[0-9]{3}',task): raise ValueError("Expected task ID")
    prompt = (ROOT/'tasks'/f'{task}.txt').read_text()
    if len(prompt)>12000: raise ValueError('Reduce the packet')
    pin, exe = (ROOT/'evidence/agent-pins.sha256').read_text().splitlines()[1].split('  ')
    if hashlib.file_digest(open(exe,'rb'),'sha256').hexdigest()!=pin: raise SystemExit('Claude binary changed. Recheck version and access.')
    env={k:os.environ[k] for k in ('HOME','USER','PATH','LANG','XDG_RUNTIME_DIR','DBUS_SESSION_BUS_ADDRESS') if k in os.environ}
    env.update(CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',CLAUDE_CODE_DISABLE_AUTO_MEMORY='1')
    base=ROOT/'runs'/task
    base.mkdir(exist_ok=True,parents=True,mode=0o700)
    def run(args,timeout=25,stdin=None):
        p=subprocess.run([exe]+args,cwd=base,env=env,input=stdin,text=True,capture_output=True,timeout=timeout)
        if not p.stdout.startswith('{'): raise RuntimeError('CLI unavailable: '+p.stderr[:240])
        return json.loads(p.stdout)
    auth=run(['auth','status','--json'])
    if not (auth.get('loggedIn') and auth.get('authMethod')=='claude.ai' and auth.get('subscriptionType') in ('pro','max') and auth.get('apiProvider')=='firstParty'): raise SystemExit('Subscription unavailable')
    cmd=['-p','--restricted','--strict-mcp-config','--tools','','--no-session-persistence','--model',MODEL,'--output-format','json','--max-turns','1']
    usage=run(cmd+['/usage'])
    if 'currently using your subscription' not in usage.get('result','').lower(): raise SystemExit('Cannot verify subscription')
    begin=time.time()
    start=base/'start'
    if not start.exists(): start.write_text(str(begin))
    remaining=2700-(begin-float(start.read_text()))
    if remaining<30: raise SystemExit('45 min limit reached')
    for i in [1,2]:
        out=base/f'attempt-{i}'
        try: out.mkdir(mode=0o700);break
        except FileExistsError: continue
    else: raise SystemExit('Both attempts used; replan.')
    meta={'task':task,'attempt':i,'input_sha256':hashlib.sha256(prompt.encode()).hexdigest(),'requested_model':MODEL,'start':begin,'tool_access':False,'status':'started','billing':'subscription reported by /usage'}
    record=out/'receipt.json'
    record.write_text(json.dumps(meta,indent=2)+'\n')
    res=run(cmd+['--effort','medium'],min(240,remaining),prompt)
    body=res.get('result','')
    models=list(res.get('modelUsage',{}))
    valid=bool(body.strip()) and not res.get('is_error',True) and models == [MODEL] and res.get('subtype')=='success'
    meta.update(elapsed=round(time.time()-begin,2),models=models,usage={k:v for k,v in res.get('usage',{}).items() if k.endswith('_tokens')},estimate_usd_not_a_bill=res.get('total_cost_usd'),status='review' if valid else 'blocked',response_sha256=hashlib.sha256(body.encode()).hexdigest())
    (out/'response.txt').write_text(body)
    record.write_text(json.dumps(meta,indent=2)+'\n')
    print(record,meta)
    if not valid: print(body[:240]);sys.exit(1)
if __name__=='__main__':
    from control import guard
    guard(sys.argv[1],'opus',invoke)
