#!/usr/bin/env python3
"""AS-160. Resume the untouched suffix of a finite Opus queue after a verified quota reset."""
import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import return_to_studio as relay

PACIFIC = ZoneInfo("America/Los_Angeles")
TIMER = "anatomical-studio-opus-recovery.timer"
SCRIPT = "tools/opus_recovery.py"
CONTROL = (*relay.PINNED, SCRIPT)
NOTICE = re.compile(
    r"You['’]ve hit your (5-hour|session|weekly) limit · resets "
    r"(?:(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) ([1-9]|[12][0-9]|3[01])(?: at|,)? )?"
    r"(1[0-2]|[1-9])(?::([0-5][0-9]))? ?(am|pm) \(America/Los_Angeles\)"
)
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def require(ok):
    if not ok:
        raise ValueError('review required')


def reset_at(text, start):
    """Use the receipt clock, not the time this check happens. Round late, never early."""
    match = NOTICE.fullmatch(text.strip())
    require(match)
    kind, month, day, hour, minute, period = match.groups()
    instant = datetime.fromtimestamp(start, timezone.utc)
    local = instant.astimezone(PACIFIC)
    hh = int(hour) % 12 + 12 * (period == 'pm')
    require(month or kind != 'weekly')
    # Later fold protects a repeated hour. Reject nonexistent wall-clock times.
    when = local.replace(hour=hh, minute=int(minute or 0), second=0, microsecond=0, fold=1)
    if month:
        when = when.replace(month=MONTHS.index(month)+1, day=int(day))
    if when <= local:
        when = when.replace(year=local.year+1) if month else when + timedelta(days=1)
    utc = when.astimezone(timezone.utc)
    require(utc.astimezone(PACIFIC).replace(tzinfo=None) == when.replace(tzinfo=None))
    require(0 < (utc-instant).total_seconds() <= (8*86400 if kind=='weekly' else 6*3600))
    return utc + timedelta(minutes=1)


def verified_limit(job, packet):
    """Only a confirmed empty, unbilled subscription rejection can be left behind."""
    base = relay.ROOT/'runs'/job
    dispatch = relay.read(base/'dispatch.json')
    attempt = base/'attempt-1'
    response = attempt/'response.txt'
    require(list(base.glob('*/receipt.json')) == [attempt/'receipt.json'])
    receipt = relay.read(attempt/'receipt.json')
    require(dispatch['status']=='interrupted-or-blocked' and dispatch['role']=='opus'
            and dispatch['task']==receipt['task']==job
            and dispatch['packet']==receipt['input_sha256']==packet
            and receipt['requested_model']==relay.MODEL and receipt['status']=='blocked'
            and receipt['attempt']==1 and receipt['tool_access'] is False
            and receipt['billing']=='subscription reported by /usage'
            and receipt['models']==[] and receipt['estimate_usd_not_a_bill']==0)
    usage = receipt['usage']
    require({'input_tokens','output_tokens'} <= usage.keys()
            and all(type(x) is int and x==0 for x in usage.values()))
    require(response.stat().st_size <= 256 and relay.digest(response)==receipt['response_sha256'])
    require(0 <= receipt['start']-dispatch['start_epoch'] <= 120)
    return reset_at(response.read_text(), receipt['start'])


def decide(orders, now):
    """Require an uninterrupted receipt prefix ending in a genuine quota hold."""
    waiting = []
    last_limit = None
    due = None
    for job, packet in orders.items():
        state = relay.result(job, packet)
        if state=='working':
            return {'state':'busy'}
        if state=='queued':
            waiting.append(job)
            continue
        require(not waiting)
        if state=='inspect':
            deadline = verified_limit(job, packet)
            due = max(deadline, due) if due else deadline
            last_limit = job
        else:
            require(state in ('review','reviewed'))
            last_limit = None
    if not waiting:
        return {'state':'empty'}
    if not last_limit:
        return {'state':'no-quota-hold'}
    return dict(state='ready' if now>=due else 'waiting', after=last_limit,
                earliest=due.astimezone(PACIFIC).isoformat(), next=waiting[0], count=len(waiting))


def active():
    if (relay.stopped() or relay.hold_until() or relay.schedule_status()!='ACTIVE'
            or (relay.STATE/'RECOVERY-OFF').exists()):
        return False
    db = relay.ROOT.parent/'workstation-bridge/orchestration/state.sqlite3'
    connection = sqlite3.connect(db.as_uri()+'?mode=ro', uri=True, timeout=2)
    try:
        root, record = connection.execute(
            "SELECT root,record FROM projects WHERE id='anatomical-studio'").fetchone()
        return root==str(relay.ROOT) and json.loads(record)['status']=='active'
    finally:
        connection.close()


def unit_state(unit):
    return subprocess.check_output(['/usr/bin/systemctl','--user','show',unit,
                                    '--property=ActiveState','--value'],text=True,timeout=8).strip()


def approved():
    require(subprocess.check_output(['git','branch','--show-current'],cwd=relay.ROOT,
                                    text=True).strip()=='main')
    return {name:relay.committed(relay.ROOT/name) for name in CONTROL}


def check(start=False):
    if not active():
        return {'state':'paused'}
    if unit_state(relay.UNIT+'.service')!='inactive':
        return {'state':'busy'}
    approved()
    decision = decide(relay.manifest(), datetime.now(timezone.utc))
    if not start or decision['state']!='ready':
        return decision
    # The same named unit as the PM launcher makes simultaneous starts exclusive.
    require(active() and unit_state(TIMER)=='active')
    subprocess.run(['/usr/bin/systemd-run','--user','--collect','--unit='+relay.UNIT,
                    '--property=RuntimeMaxSec=186min','--property=UMask=0077',
                    '--working-directory='+str(relay.ROOT),'/usr/bin/python3','-I',
                    str(relay.ROOT/SCRIPT),'resume',decision['after']], check=True,timeout=15)
    return dict(decision,state='requested')


def resume(held):
    # Called only inside the transient worker, with both process and file exclusion.
    with (relay.STATE/'queue.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        pins = approved()
        original = relay.manifest()
        decision = decide(original, datetime.now(timezone.utc))
        require(decision['state']=='ready' and decision['after']==held)
        offset = len(original)-decision['count']
        deadline = time.monotonic()+180*60

        def allowed():
            return (time.monotonic()<deadline and active() and unit_state(TIMER)=='active'
                    and all(relay.digest(relay.ROOT/name)==pin for name,pin in pins.items()))

        def refresh():
            nonlocal original
            new = relay.manifest()
            require(list(new.items())[:len(original)]==list(original.items()))
            original = new
            return dict(list(new.items())[offset:])

        def launch(job):
            current = refresh()
            require(job in current and relay.result(job,current[job])=='queued')
            require(allowed())
            return subprocess.run(['/usr/bin/python3',str(relay.ROOT/'agents/opus.py'),job],
                                  cwd=relay.ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL,timeout=315).returncode

        require(allowed())
        relay.record('quota-resume', after=held, job=decision['next'])
        status = relay.reserve(refresh(),launch,allowed,refresh)
        relay.record('recovery-finished', outcome=status)
        return {'state':status}


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('status','check','resume'))
    parser.add_argument('held',nargs='?')
    args=parser.parse_args()
    try:
        require(relay.STATE.resolve()==relay.STATE and relay.STATE.is_dir())
        outcome = resume(args.held) if args.action=='resume' else check(args.action=='check')
    except (ValueError, KeyError, TypeError, OSError, OverflowError, AttributeError,
            sqlite3.Error, subprocess.SubprocessError, IndexError):
        outcome = {'state':'review-required'}
    print(json.dumps(outcome))
    return int(outcome['state'] in ('review-required','inspect'))


if __name__=='__main__':
    sys.exit(main())
