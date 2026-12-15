"""Read only the studio's project ledger and allowlisted status fields. No server."""
from pathlib import Path
import fcntl, hashlib, json, math, os, re, sqlite3, tempfile, time
from contextlib import closing
if __package__:
    from .activity import worker_event
else:
    from activity import worker_event

ROOT = Path(__file__).resolve().parents[1]
DB = Path('/home/alex/Projects/workstation-bridge/orchestration/state.sqlite3')
BOOT = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
JOB = re.compile(r'AS-\d{3,}')
STATUSES = {'completed':'done','blocked':'blocked','cancelled':'cancelled',
            'interrupted':'interrupted','planned':'planned','running':'assigned'}

def data(path,root):
    limit = 262144 if path == root / "dashboard/labels.json" else 65536
    if path.resolve() != path or not path.is_relative_to(root) or not path.is_file() or path.stat().st_size>limit:
        raise ValueError("Unsafe record")
    obj=json.loads(path.read_bytes())
    if type(obj)!=dict: raise ValueError("Invalid record")
    return obj

def alive(d):
    pid=d.get('manager_pid')
    if d.get('boot')!=BOOT or type(pid)!=int or pid < 1: return False
    try:
        fields=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
        return fields[0] not in ('Z','X') and fields[19]==d.get('proc_start')
    except (IndexError,OSError):return False

def pm_tasks(db,labels,now,warnings):
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=1)) as con:
        con.execute('PRAGMA query_only=ON')
        records=con.execute("SELECT id,record FROM tasks WHERE project='anatomical-studio'").fetchall()
    skipped=0
    for key,record in records:
        try:
            v=json.loads(record)
            if not isinstance(v,dict): raise ValueError()
            if v.get('role') not in ('conductor','reviewer','researcher','builder','render'):continue
            ref=JOB.match(v.get('objective',''))
            # Publish approved summaries only. No raw objectives, owners or evidence.
            job,title,note=labels.get(key,[ref.group() if ref else 'Project','Project assignment','Details have not been published yet.'])
            state=STATUSES.get(v.get('status'),'invalid')
            t=float(v['updated'])
            if not math.isfinite(t) or not 0<t<=now+10:raise ValueError()
            if state=='assigned' and v.get('boot')!=BOOT:state='interrupted'
            if state=='assigned' and now-t>1800:state='stale'
            owner=str(v.get('owner') or '')
            if owner.startswith('claude-code-'):agent='opus'
            elif owner.startswith('qwen-'):agent='qwen'
            elif not owner or owner.startswith('codex-'):agent='codex'
            else:raise ValueError()
            token=hashlib.sha256(key.encode()).hexdigest()[:16]
            yield dict(id=job,title=title,note=note,agent=agent,state=state,at=t,
                       source='ledger',ref='ledger-'+token,checked=False,
                       started=t if state=='assigned' else None,
                       ended=t if state=='done' else None,duration=None)
        except (ValueError,KeyError,TypeError,OverflowError):
            skipped+=1
    if skipped:warnings.append(f'Project records skipped due to missing or invalid data: {skipped}.')


def worker_record(root,path,labels,now):
    job=path.name
    dpath=path/'dispatch.json'
    d=data(dpath,root) if dpath.exists() else {}
    matches=[r for r in path.glob('*/receipt.json') if re.fullmatch(r'(attempt-)?[0-9]+',r.parent.name)]
    if len(matches)>1:raise ValueError('Multiple receipts')
    r=data(matches[0],root) if matches else {}
    fallback=labels.get(job,[None])[0]
    role=d.get('role',fallback)
    if role not in ('opus','qwen'):raise ValueError('Unknown worker')
    if r:
        r['recorded']=matches[0].stat().st_mtime
    evidence=root/'evidence'/f'{job}-{role}.json'
    checked=False
    if evidence.exists() and r:
        archived=data(evidence,root)
        checked=(archived.get('status')=='review' and archived.get('task')==job
                 and bool(re.fullmatch('[a-f0-9]{64}',str(r.get('response_sha256',''))))
                 and archived=={k:v for k,v in r.items() if k!='recorded'})
    event=worker_event(job,role,d,r,checked,alive(d),now)
    who,title,note=labels.get(job,[role,'Worker assignment','No public summary yet.'])
    if who!=role:raise ValueError('Conflicting role')
    at=event['ended'] or event['started'] or path.stat().st_mtime
    event.update(title=title,note=note,at=at,source='worker',ref='worker-'+job)
    return event

def snapshot(root=ROOT,db=DB):
    config=data(root/'dashboard/labels.json',root)
    labels=config['work']
    now=time.time()
    events=[]; warnings=[]
    try:
        events.extend(pm_tasks(db,labels,now,warnings))
    except (OSError,sqlite3.Error,ValueError,KeyError,TypeError):
        warnings.append('The project ledger is unavailable. Direct assignments are unconfirmed.')
    path=root/'runs'
    if not path.is_dir() or path.resolve()!=path:
        warnings.append('Worker records are unavailable.')
    else:
        for folder in path.iterdir():
            if not JOB.fullmatch(folder.name): continue
            try:
                if folder.is_symlink() or not folder.is_dir():raise ValueError()
                events.append(worker_record(root,folder,labels,now))
            except (OSError,TypeError,KeyError,ValueError,OverflowError,IndexError):
                warnings.append(folder.name+' has an unreadable or ambiguous record.')
    # Pending jobs have no timestamp until dispatch. Do not expose packet contents.
    queue=root/'tasks/queue.json'
    if queue.is_file() and path.is_dir() and not (path/'return/STOP').exists():
        try:
            for job,pin in data(queue,root).items():
                if not JOB.fullmatch(job) or not re.fullmatch('[a-f0-9]{64}',str(pin)):
                    raise ValueError()
                if os.path.lexists(path/job):continue
                role,title,note=labels[job]
                if role!='opus':raise ValueError()
                events.append(dict(agent=role,id=job,source='worker',ref='worker-'+job,
                                   title=title,note=note,state='planned',at=0,started=None,
                                   ended=None,duration=None,checked=False))
        except (OSError,KeyError,TypeError,ValueError):
            warnings.append('Check the Opus queue before dispatch.')
    try:
        text=(root/'START_HERE.md').read_text()
        counts=re.search(r'(\d+)/5 milestones accepted, (\d+)/3 cases selected, (\d+)/6 scored runs',text)
        nums=list(map(int,counts.groups())) if counts else []
        if len(nums)!=3 or any(a>b for a,b in zip(nums,[5,3,6])):raise ValueError()
        decision=re.search(r'^\*\*Next (?:decision|action|task[^*]*)\*\* · (.+)$',text,re.M)
        next_step=re.sub(r'\[([^\]]+)\]\([^)]+\)',r'\1',decision[1])[:320] if decision else 'Refer to the current project handoff.'
    except (OSError,ValueError):
        nums=[None]*3;next_step='Check the current project handoff.'
        warnings.append('Pilot progress could not be read.')
    return dict(asOf=now,events=sorted(events,key=lambda e:e['at'],reverse=True),
                warnings=warnings,counts=nums,next=next_step,stages=config['milestones'])

def replace(path,body):
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        f.write(body)
    os.replace(f.name,path)

def publish(root=ROOT,db=DB):
    dest=root/'delivery/dashboard'
    if dest.resolve()!=dest:raise ValueError('Unexpected output path')
    dest.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (dest/'.publish.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        payload=json.dumps(snapshot(root,db),allow_nan=False,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')
        html=(root/'dashboard/index.html').read_text()
        replace(dest/'studio-feed.js','window.studioReport('+payload+');\n')
        replace(dest/'index.html',html.replace('/*PAYLOAD*/null',payload))
    return dest/'index.html'

if __name__=='__main__':print(publish())
