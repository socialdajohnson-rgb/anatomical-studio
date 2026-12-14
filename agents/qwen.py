"""One offline, CPU-only styling or log draft. No server, tools or agent actions."""
from pathlib import Path
import json, os, re, hashlib, subprocess, sys, time
ROOT=Path(__file__).resolve().parents[1]
BRIDGE=Path('/home/alex/Projects/workstation-bridge')
def conductor(*args):
    return json.loads(subprocess.check_output([BRIDGE/'.venv/bin/python',BRIDGE/'conductor.py',*args],cwd=BRIDGE))
def invoke(task):
    if not re.fullmatch('AS-[0-9]{3}',task): raise ValueError('Expected task ID')
    cmdline=['--offline','-ngl','0','--device','none','--no-op-offload','--fit','off','-t','6','-c','4096','-n','320','--temp','0','--jinja','--reasoning','off','--single-turn','--color','off','--no-display-prompt','--simple-io','--no-warmup']
    packet=(ROOT/'tasks'/f'{task}.txt').read_text()
    if len(packet.encode())>6000: raise ValueError('Keep tasks short')
    pins=[line.split('  ') for line in (ROOT/'evidence/agent-pins.sha256').read_text().splitlines()]
    (binsha,exe),(sha,model)=pins[0],pins[2]
    if hashlib.file_digest(open(exe,'rb'),'sha256').hexdigest()!=binsha: raise SystemExit('CLI upgrade needs review')
    if sha!='ac0e2c1189e055faa36eff361580e79c5bd6f8e76bffb4ce547f167d53e31a61' or Path(model).stat().st_size!=22134528992: raise SystemExit('Check model pin')
    base=ROOT/'runs'/task
    base.mkdir(exist_ok=True,parents=True,mode=0o700)
    out=base/str(time.time_ns())
    out.mkdir(mode=0o700)
    start=time.monotonic()
    lease=conductor('acquire','local-cpu','--owner','anatomical-studio-'+task,'--seconds','300')
    try:
        if hashlib.file_digest(open(model,'rb'),'sha256').hexdigest()!=sha: raise SystemExit('Model hash mismatch')
        receipt={'task':task,'profile':'Qwen3.6-35B-A3B-UD-Q4_K_M','weights_sha256':sha,'backend':binsha,'args':cmdline,'prompt_sha256':hashlib.sha256(packet.encode()).hexdigest(),'verification_sec':round(time.monotonic()-start,2),'status':'started'}
        record=out/'receipt.json'
        record.write_text(json.dumps(receipt,indent=2)+'\n')
        t=time.monotonic()
        run=subprocess.run([exe,'-m',model,*cmdline,'-p',packet],stdin=subprocess.DEVNULL,text=True,cwd=out,env={'HOME':str(out),'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','CUDA_VISIBLE_DEVICES':''},capture_output=True,timeout=155)
        (out/'response.txt').write_text(run.stdout)
        (out/'cli.log').write_text(run.stderr)
        receipt.update(status='review' if not run.returncode and run.stdout.strip() else 'blocked',returncode=run.returncode,elapsed_sec=round(time.monotonic()-t,2),response_sha256=hashlib.sha256(run.stdout.encode()).hexdigest())
        record.write_text(json.dumps(receipt,indent=2)+'\n')
        print(out,receipt['status'],receipt['elapsed_sec'])
        if receipt['status']=='blocked':print(run.stderr[-340:]);sys.exit(1)
    finally:conductor('release',lease['token'])
if __name__=='__main__':
    from control import guard
    guard(sys.argv[1],'qwen',invoke)
