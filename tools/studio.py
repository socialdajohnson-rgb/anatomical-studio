"""Project coordinator. Call for status changes so the local board refreshes too."""
from pathlib import Path
import subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
BRIDGE=Path('/home/alex/Projects/workstation-bridge')
sys.path.insert(0,str(ROOT))
from dashboard.publish import publish
def main(args):
    if args and args[0] in ('task','checkpoint','transition'):
        cmd=args[0]
        call=[BRIDGE/'.venv/bin/python',BRIDGE/'conductor.py']
        if cmd=='transition':
            import sqlite3
            if len(args)<2:raise SystemExit("Expected a task ID")
            db=sqlite3.connect((BRIDGE/'orchestration/state.sqlite3').as_uri()+'?mode=ro',uri=True)
            if not db.execute("SELECT 1 FROM tasks WHERE id=? AND project='anatomical-studio'",(args[1],)).fetchone():
                raise SystemExit('Expected an Anatomical Studio task')
            db.close()
        elif args[1:2]!=['anatomical-studio']:raise SystemExit('Expected anatomical-studio')
        rc=subprocess.call(call+args,cwd=BRIDGE)
        if rc:return rc
    elif args!=['refresh']:raise SystemExit('Use refresh or a project conductor command: task / transition / checkpoint')
    print('Dashboard:',publish(),file=sys.stderr)
    return 0
if __name__=='__main__':sys.exit(main(sys.argv[1:]))
