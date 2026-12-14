#!/usr/bin/env python3
"""Anatomical Studio hourly callback and finite Opus batch. Python 3.12, stdlib."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import tomllib
from datetime import datetime, timezone

ROOT = Path("/home/alex/Projects/anatomical-studio")
STATE = ROOT / "runs" / "return"
UNIT = "anatomical-studio-opus"
MODEL = "claude-opus-5-5"
MAX_ORDERS = 72
WAVE = 12
PINNED = ("agents/opus.py", "agents/control.py", "evidence/agent-pins.sha256",
          "dashboard/publish.py", "dashboard/activity.py", "tools/return_to_studio.py")
PROMPT = """Return to Anatomical Studio in /home/alex/Projects/anatomical-studio every hour until Alex tells you to stop. Run python3 tools/return_to_studio.py tick from there first. If Alex has stopped this callback or the script reports stopped, remove this hourly automation using automation_update and end the turn. Preserve the separate daily progress check unless Alex asks otherwise.
Resume from START_HERE.md, AGENTS.md, the project ledger, current Git status, queue and receipts. After any interruption or usage limit, reconcile the last completed step and actual running processes before acting. Never replay a dispatched job. Continue the highest priority authorized work this hour, with tests and a checkpoint. Keep one primary task, avoid conflicting edits and preserve the project dashboard. Review Opus drafts against independent checks before integration. Check the reserve first. Keep enough approved work queued for the next hour plus a buffer whenever scope permits. Refill in advance, before reading long results. Prefer Opus test design, focused technical reviews and integration work. Use the local review summary, inspect exceptions first, and retain independent PM acceptance. Follow the AS-032 queue procedure in agents/README.md. Use only reviewed synthetic or public text packets and the pinned subscription launcher. Keep the queue finite and prevent duplicate workers. Alex delegated routine project decisions to the PM. Decide, document and continue without waiting for approval within the public pilot. The PM may make bounded public data transfers and isolated, verified project-local software installs under the storage and acquisition checks in AGENTS.md and plan/cases.md. Keep raw data out of worker packets. Preserve the 1 TB ceiling, zero new spend, privacy and system boundaries. Leave personal data, external sharing and final creative acceptance to Alex. If blocked, continue the next independent pilot task. If none remains, preserve the blocker and next step without inventing work. Never change accounts, providers or payment settings to evade limits. Follow the agreed daily, milestone and blocker reporting cadence. Keep the hourly callback enabled until Alex explicitly stops it."""

def digest(path):
    if path.resolve() != path or not path.is_file():
        raise ValueError("Missing or redirected file")
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("Unsafe record")
    return json.loads(path.read_bytes())

def committed(path):
    text = subprocess.check_output(["git", "show", "HEAD:"+str(path.relative_to(ROOT))], cwd=ROOT)
    if hashlib.sha256(text).hexdigest() != digest(path):
        raise ValueError("Uncommitted launcher or work order")
    return hashlib.sha256(text).hexdigest()

def manifest():
    path = ROOT / "tasks/queue.json"
    committed(path)
    orders = read(path)
    if not isinstance(orders, dict) or not 1 <= len(orders) <= MAX_ORDERS:
        raise ValueError("Unexpected queue size")
    for job, expected in orders.items():
        if not re.fullmatch("AS-[0-9]{3}", job):
            raise ValueError("Invalid work order ID")
        packet = ROOT / "tasks" / (job+".txt")
        if committed(packet) != expected or not packet.read_bytes().startswith(b"Worker: opus\n"):
            raise ValueError("Wrong packet or worker")
    return orders

def result(job, expected):
    base = ROOT / "runs" / job
    if not os.path.lexists(base):
        if list((ROOT / "evidence").glob(job+"-*.json")):
            return "inspect"
        return "queued"
    try:
        d = read(base / "dispatch.json")
        if d["task"] != job or d["role"] != "opus" or d["packet"] != expected:
            return "inspect"
        if d["status"] == "running":
            pid = d["manager_pid"]
            if type(pid) is not int or pid < 1 or d["boot"] != Path("/proc/sys/kernel/random/boot_id").read_text().strip():
                return "inspect"
            proc = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            return "working" if proc[0] not in ("Z","X") and proc[19] == d["proc_start"] else "inspect"
        if d["status"] != "pending-review":
            return "inspect"
        files = list(base.glob("*/receipt.json"))
        if len(files) != 1:
            return "inspect"
        r = read(files[0])
        if (r["task"] != job or r["status"] != "review" or r["models"] != [MODEL]
                or r["tool_access"] is not False or r["input_sha256"] != expected
                or r["response_sha256"] != digest(files[0].with_name("response.txt"))):
            return "inspect"
        checked = ROOT / "evidence" / (job+"-opus.json")
        if not checked.exists():
            return "review"
        return "reviewed" if r == read(checked) else "inspect"
    except (ValueError, TypeError, KeyError, OSError, IndexError):
        return "inspect"

def record(kind, **values):
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with (STATE / "events.jsonl").open("a") as stream:
        stream.write(json.dumps(dict(at=stamp, event=kind, **values))+"\n")

def stopped():
    return os.path.lexists(STATE / "STOP")

def hold_until(now=None):
    path=ROOT/'tasks/opus-hold.json'
    if not os.path.lexists(path):
        return None
    value=read(path)['earliest_recheck']
    moment=datetime.fromisoformat(value)
    if moment.tzinfo is None:
        raise ValueError("Opus hold needs a timezone")
    return value if moment > (now or datetime.now(timezone.utc)) else None

def report(orders):
    return {job:result(job, pin) for job, pin in orders.items()}

def batch(orders, launch, allow):
    # Immutable finite list. An earlier result may await review while a separate
    # assignment proceeds. Results never supply commands, input or authorization.
    for job, pin in orders.items():
        if not allow():
            return "stopped"
        status = result(job, pin)
        if status in ("review", "reviewed"):
            continue
        if status != "queued":
            return status
        record("dispatch", job=job)
        if launch(job) != 0 or result(job,pin) != "review":
            record("hold",job=job)
            return "inspect"
        record("returned",job=job)
    return "drained"

def reserve(orders, launch, allow, refresh):
    # A new signed-off Git manifest can add jobs at the tail. No draft is an order.
    cursor = 0
    while cursor < len(orders):
        if not allow():
            return "stopped"
        wave = dict(list(orders.items())[cursor:cursor+WAVE])
        status = batch(wave, launch, allow)
        if status != "drained":
            return status
        cursor += len(wave)
        record("wave-finished", count=cursor)
        updated = refresh()
        if (len(updated)>MAX_ORDERS or
                list(updated.items())[:len(orders)] != list(orders.items())):
            return "inspect"
        orders = updated
    return "drained"

def run_batch(orders):
    with (STATE / "queue.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        pins = {name:committed(ROOT/name) for name in PINNED}
        deadline = time.monotonic()+180*60
        def allowed():
            return (not stopped() and time.monotonic()<deadline and
                    all(digest(ROOT/n)==h for n,h in pins.items()))
        def launch(job):
            # Check the committed manifest and exact local packet immediately
            # before every launch. Never execute a model-generated command.
            current=manifest()
            if list(current.items())[:len(orders)] != list(orders.items()) or job not in current:
                return 1
            if stopped():
                return 1
            return subprocess.run([sys.executable, str(ROOT/"agents/opus.py"),job],
                    cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,timeout=315).returncode
        def refresh():
            nonlocal orders
            updated=manifest()
            if list(updated.items())[:len(orders)]==list(orders.items()):
                orders=updated
            return updated
        outcome = reserve(orders,launch,allowed,refresh)
        record(outcome)
        return outcome

def schedule_status():
    # Only the Codex scheduler changes registrations. These files are read-only.
    folder=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))/'automations'
    try:
        path=folder/'1489c445-a2b6-42b2-94d2-21b9403c0d3b'/'automation.toml'
        spec=tomllib.loads(path.read_text())
        if (spec.get('target_thread_id')!='01a27337-c6d6-7e73-8b0d-f8e766d8de08'
                or spec.get('kind')!='heartbeat' or spec.get('prompt')!=PROMPT
                or "FREQ=HOURLY" not in spec.get("rrule","").split(";")):
            return "check schedule"
        return spec["status"]
    except (OSError,ValueError,KeyError):
        return "unverified"

def handoff(states):
    pending=[]
    for folder in sorted((ROOT/'runs').glob('AS-[0-9][0-9][0-9]')):
        job=folder.name
        packet=ROOT/'tasks'/(job+'.txt')
        if packet.is_file() and packet.read_bytes().startswith(b'Worker: opus'):
            status=result(job,digest(packet))
            if status in ('inspect','review','working'):
                pending.append([job,status])
    queued=sum(v=="queued" for v in states.values())
    return dict(hourly=schedule_status(),opus_hold_until=hold_until(),waiting=queued,refill_due=queued<=24,
                working=[job for job,status in pending if status=="working"],
                returned=sum(v=="review" for _,v in pending),
                jobs=states, outstanding=pending)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["prompt","tick","status","start-batch","batch","stop"])
    cmd=p.parse_args().command
    if cmd=="prompt":
        print(PROMPT)
        return
    os.umask(0o077)
    if STATE.resolve()!=STATE:
        raise SystemExit("Invalid state directory")
    STATE.mkdir(parents=True,exist_ok=True,mode=0o700)
    if cmd=="stop":
        (STATE/"STOP").touch(exist_ok=True)
        record("stop")
        subprocess.run([sys.executable,str(ROOT/'tools/studio.py'),'refresh'],cwd=ROOT)
    if stopped():
        print("stopped — no further dispatch. Remove only the hourly callback in Scheduled.")
        return
    orders=manifest()
    states=report(orders)
    if cmd=="tick":
        # Review is independent of worker availability. A tick never resends an order.
        record("hourly-return",jobs=states)
    if cmd in ("start-batch","batch"):
        until=hold_until()
        if until:
            raise SystemExit("Opus subscription on hold until at least "+until)
    if cmd=="start-batch":
        if "queued" not in states.values() or "inspect" in states.values() or "working" in states.values():
            raise SystemExit("No safe batch start. Check status.")
        for name in PINNED:
            committed(ROOT/name)
        subprocess.run(["/usr/bin/systemd-run","--user","--collect","--unit="+UNIT,
                        "--property=RuntimeMaxSec=186min","--property=UMask=0077",
                        "--working-directory="+str(ROOT),sys.executable,str(ROOT/"tools/return_to_studio.py"),"batch"],
                       check=True)
    elif cmd=="batch":
        status=run_batch(orders)
        if status!="drained":
            raise SystemExit(status)
    else:
        print(json.dumps(handoff(states),indent=2))

if __name__=="__main__":
    main()
