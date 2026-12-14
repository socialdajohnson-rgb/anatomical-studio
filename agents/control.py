"""One-shot, project-local work orders. All replies require manager review."""
import fcntl
import sys
import threading
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
def update_view():
    if ROOT!=Path(__file__).resolve().parents[1]: return
    try:
        if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
        from dashboard.publish import publish
        publish()
    except Exception as exc:
        print('Dashboard update unavailable:',type(exc).__name__,file=sys.stderr)

def guard(task, role, worker):
    if not re.fullmatch(r'AS-[0-9]{3}',task):
        raise SystemExit('Expected AS-NNN')
    if role not in ('qwen','opus'):
        raise SystemExit('Unrecognized role')
    os.umask(0o077)
    runs = ROOT/'runs'
    runs.mkdir(exist_ok=True)
    if runs.resolve()!=runs or (runs/task).is_symlink():
        raise SystemExit('Unexpected output redirect')
    with (runs/'.dispatch.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('A worker is active')
        record = runs/task/'dispatch.json'
        if record.exists() or list((ROOT/'evidence').glob(task+'-*.json')) or (runs/task).exists():
            raise SystemExit('Existing attempt. Recover it before considering further work.')
        taskpath=ROOT/'tasks'/f'{task}.txt'
        if not taskpath.is_file() or taskpath.resolve()!=taskpath:
            raise SystemExit('Missing or linked packet')
        def git(*args):
            return subprocess.check_output(['git',*args],cwd=ROOT)
        approved=git('show','HEAD:tasks/'+taskpath.name)
        if not approved.startswith(f'Worker: {role}\n'.encode()):
            raise SystemExit('Worker identity differs from packet header')
        if taskpath.read_bytes()!=approved:
            raise SystemExit('Packet differs from committed work order')
        record.parent.mkdir(mode=0o700)
        info=dict(task=task,role=role,base=git('rev-parse','HEAD').decode().strip(),
                  packet=hashlib.sha256(approved).hexdigest(),start_epoch=time.time(),
                  manager_pid=os.getpid(),
                  proc_start=Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19],
                  boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                  branch='worker/'+task+'-1',status='running')
        def stamp(status):
            info.update(status=status)
            tmp=record.with_suffix('.tmp')
            tmp.write_text(json.dumps(info,indent=2)+'\n')
            tmp.replace(record)
            update_view()
        stamp('running')
        stop=threading.Event()
        def refresh():
            while not stop.wait(10): update_view()
        pulse=threading.Thread(target=refresh,daemon=True)
        pulse.start()
        try:
            worker(task)
        except BaseException:
            stamp('interrupted-or-blocked')
            raise
        finally:
            stop.set()
            pulse.join(timeout=2)
        stamp('pending-review')
