"""Space preflight for the single Anatomical Studio writer. No disk reservation."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
WORKTREES = Path('/home/alex/.codex/worktrees')
LIMIT = 1_000_000_000_000  # decimal TB
FREE_FLOOR = 100_000_000_000  # operating margin for other workstation use


def budget(used, free, extra=0):
    """Compare maximum incremental disk demand, including scratch, to both limits."""
    if any(type(x) is not int or x < 0 for x in (used, free, extra)):
        raise ValueError('Expected nonnegative integer byte counts')
    remaining = min(LIMIT - used, free - FREE_FLOOR)
    return dict(limit_bytes=LIMIT, project_bytes=used, free_bytes=free,
                reserve_bytes=FREE_FLOOR, usable_bytes=max(0, remaining),
                requested_bytes=extra, fits=extra <= remaining)


def roots():
    records = subprocess.check_output(
        ['git','worktree','list','--porcelain','-z'], cwd=ROOT).split(b'\0')
    paths = [Path(x[9:].decode()) for x in records if x.startswith(b'worktree ')]
    if not paths or paths[0] != ROOT:
        raise ValueError('Run from the primary project checkout')
    for path in paths[1:]:
        if (not path.is_absolute() or not path.is_relative_to(WORKTREES)
                or path.name != ROOT.name or path.parent.parent != WORKTREES
                or path.parent.name in ('.','..')):
            raise ValueError('Unexpected worktree location')
    for path in paths:
        if path.resolve(strict=True) != path or path.stat().st_dev != ROOT.stat().st_dev:
            raise ValueError('Redirected or cross-device project path')
    return paths


def check(extra=0):
    # Count allocated blocks once across checkouts. Never follow symlinks.
    total = subprocess.check_output(
        ['du','-x','-s','-c','-B1','--',*roots()], cwd=ROOT).splitlines()[-1]
    return budget(int(total.split()[0]), shutil.disk_usage(ROOT).free, extra)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extra-bytes', type=int, default=0)
    result = check(parser.parse_args().extra_bytes)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['fits'] else 1)
