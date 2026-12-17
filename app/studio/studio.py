"""Anatomical Studio: turn a CT DICOM folder into an offline 3D viewer and an editable Blender scene.

    studio doctor                         check the install, models, isolation and Blender
    studio demo [--engine truth]          fabricated test scan through the whole chain
    studio list FOLDER                    CT series found in a folder, with reasons for any held
    studio build FOLDER [--series N]      build one series (see --help for options)
    studio rebuild WORK_DIR               rebuild surfaces, viewer and scene from a kept workspace

Every stage that reads scan data runs in a separate process without network access (bubblewrap
on Linux, sandbox-exec on macOS) and writes only inside a private temporary workspace. Outputs go
to one private folder per build. Nothing is uploaded; there is no telemetry.

The shapes are automatic estimates from a segmentation model. They can miss or mislabel
structures. Not for diagnosis or any medical decision.
"""
import argparse
import datetime
import fcntl
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
APP = HERE.parent
VERSION = (APP / 'VERSION').read_text().strip() if (APP / 'VERSION').exists() else 'dev'
sys.path.insert(0, str(HERE))
import assets  # noqa: E402

DARWIN = sys.platform == 'darwin'
MAC_PROFILE = """(version 1)
(allow default)
(deny network*)
(allow network* (local unix-socket) (remote unix-socket))
(deny file-write*)
(allow file-write* (subpath (param "WORK")))
(allow file-write-data (literal "/dev/null"))
"""
LABELS = {'fixture': 'Making a fabricated test scan', 'list': 'Reading series headers',
          'import': 'Checking the selection and decoding slices',
          'segment': 'Segmenting', 'meshes': 'Building 3D surfaces',
          'interior': 'Building intensity layers', 'viewer': 'Writing the offline viewer',
          'atlas': 'Preparing section textures', 'refine': 'Outlining the body and unlabelled bone', 'build': 'Building the Blender scene',
          'verify': 'Reopening and checking the scene', 'render': 'Rendering preview images'}
SEGMENT_LABELS = {'cpu': 'Segmenting on the CPU', 'mps': 'Segmenting on the Apple GPU (Metal)'}
TIMEOUT = dict(segment=4 * 3600, render=3600)
MIN_FREE = 12 * 1024**3
BLENDER_MIN = (4, 2)
BLENDER_TESTED = '5.3'
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')
NOTICE = ('Shapes are automatic estimates and can miss or mislabel structures. Not for diagnosis. '
          'The outputs contain your scan: keep them private.')


class Stopped(Exception):
    pass


def say(*parts):
    print(*parts, flush=True)


# ---------------------------------------------------------------- locations

def default_home():
    if os.environ.get('STUDIO_HOME'):
        return Path(os.environ['STUDIO_HOME'])
    if DARWIN:
        return Path.home() / 'Library' / 'Application Support' / 'Anatomical Studio'
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'anatomical-studio'


def default_out():
    # macOS: the home folder itself, because iCloud "Desktop & Documents" would upload ~/Documents.
    if DARWIN:
        return Path.home() / 'Anatomical Studio'
    docs = Path.home() / 'Documents'
    return (docs if docs.is_dir() else Path.home()) / 'Anatomical Studio'


def private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = path.lstat()
    if path.is_symlink() or st.st_uid != os.getuid():
        raise Stopped(f'{path} must be a folder you own (not a link).')
    if st.st_mode & 0o077:
        path.chmod(0o700)
    return path


def weights_dir(home):
    return Path(os.environ.get('STUDIO_WEIGHTS') or home / 'weights-v1')


# ---------------------------------------------------------------- isolation

def _bwrap_base(work, reads):
    cmd = ['bwrap', '--die-with-parent', '--new-session', '--unshare-net', '--unshare-ipc', '--unshare-pid',
           '--ro-bind', '/', '/', '--dev', '/dev', '--proc', '/proc']
    for path in reads:
        cmd += ['--ro-bind', str(path), str(path)]
    return cmd + ['--bind', str(work), str(work), '--']


def isolation():
    """Name of the available isolation method, or None."""
    if DARWIN:
        return 'sandbox-exec' if Path('/usr/bin/sandbox-exec').is_file() else None
    if shutil.which('bwrap'):
        with tempfile.TemporaryDirectory() as d:
            probe = _bwrap_base(Path(d), []) + ['true']
            if subprocess.run(probe, capture_output=True).returncode == 0:
                return 'bubblewrap'
    if shutil.which('unshare') and subprocess.run(
            ['unshare', '--user', '--map-root-user', '--net', '--', 'true'], capture_output=True).returncode == 0:
        return 'unshare'
    return None


def boxed(cmd, work, inputs=(), method=None):
    """Wrap cmd so it has no network and (bubblewrap, sandbox-exec) writes only inside work."""
    method = method or isolation()
    if os.environ.get('STUDIO_UNISOLATED') == '1':
        return cmd
    if method == 'bubblewrap':
        return _bwrap_base(work, inputs) + cmd
    if method == 'unshare':
        return ['unshare', '--user', '--map-root-user', '--net', '--'] + cmd
    if method == 'sandbox-exec':
        return ['/usr/bin/sandbox-exec', '-D', 'WORK=' + str(work.resolve()), '-p', MAC_PROFILE] + cmd
    raise Stopped('No network isolation is available. Linux: install bubblewrap (bwrap). '
                  'See README, "Isolation".')


def short_tmp(work, method):
    """TMPDIR for a stage: a short alias of work/tmp (as-XXXX/t in the system temp folder).

    Multiprocessing puts Unix sockets in TMPDIR and their paths must stay under 104-108 bytes;
    the workspace path can be longer. Files still land in work/tmp, the only writable place.
    """
    tmp = private_dir(work / 'tmp')
    link = work / 'tmp-link'
    if not link.is_symlink():
        alias = Path(tempfile.mkdtemp(prefix='as-', dir='/private/tmp' if DARWIN else '/tmp'))
        (alias / 't').symlink_to(tmp, target_is_directory=True)
        link.symlink_to(alias / 't')
    return str(link.readlink())


def stage_env(work, home, threads, method=None):
    env = dict(HOME=str(work), TMPDIR=short_tmp(work, method), PATH='/usr/bin:/bin:/usr/sbin:/sbin', LANG='C.UTF-8',
               PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1',
               OMP_NUM_THREADS=str(threads), MKL_NUM_THREADS=str(threads), OPENBLAS_NUM_THREADS=str(threads),
               VECLIB_MAXIMUM_THREADS=str(threads), ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS=str(threads),
               MPLCONFIGDIR=str(work / 'matplotlib'), XDG_CACHE_HOME=str(work / 'cache'),
               HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', CUDA_VISIBLE_DEVICES='',
               TOTALSEG_HOME_DIR=str(work / 'seg'), TOTALSEG_WEIGHTS_PATH=str(weights_dir(home).resolve()),
               TORCH_FORCE_WEIGHTS_ONLY_LOAD='1')
    if os.environ.get('STUDIO_UNISOLATED') == '1':
        env['STUDIO_UNISOLATED'] = '1'
    return env


# ---------------------------------------------------------------- stages

class Session:
    """One build: a private temporary workspace, its stage runner and timings."""

    def __init__(self, home, threads, keep=False, work=None):
        self.home, self.threads, self.keep = home, threads, keep
        self.method = isolation()
        if self.method is None and os.environ.get('STUDIO_UNISOLATED') != '1':
            boxed([], home)  # raises with the explanation
        if work is None:
            root = private_dir(home / 'work')
            clean_stale(root)
            work = Path(tempfile.mkdtemp(dir=root, prefix='build-'))
            (work / '.studio-scratch').touch(mode=0o600)
        self.work = work
        self.lock = (work / '.studio-scratch').open('a')
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.run = work / 'run'
        self.logs = private_dir(work / 'logs')
        private_dir(work / 'tmp')
        self.timings = {}

    def close(self, ok):
        self.lock.close()
        link = self.work / 'tmp-link'
        if link.is_symlink():
            shutil.rmtree(link.readlink().parent, ignore_errors=True)
            link.unlink()
        if not self.keep:
            shutil.rmtree(self.work, ignore_errors=True)
        else:
            (self.work / '.keep').touch()
            say(f'   Workspace kept: {self.work}  (contains the decoded scan; delete it when done)')

    def _go(self, name, cmd, inputs=(), stdin=None, timeout=None, *, label=None):
        label = label or LABELS[name]
        say('   ' + label + '...')
        t = time.monotonic()
        log = (self.logs / f'{name}.log').open('wb')
        cmd = boxed(cmd, self.work, inputs, self.method)
        proc = subprocess.Popen(cmd, cwd=self.work, env=stage_env(self.work, self.home, self.threads, self.method),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, start_new_session=True)
        try:
            out, _ = proc.communicate(stdin, timeout=timeout or TIMEOUT.get(name, 3600))
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            os.killpg(proc.pid, 9)
            proc.wait()
            raise Stopped(f'Stopped while {label.lower()} (timed out or cancelled).') from None
        finally:
            log.close()
        self.timings[name] = round(time.monotonic() - t, 1)
        if proc.returncode:
            reason = [ln for ln in (self.logs / f'{name}.log').read_text(errors='replace').splitlines()
                      if ln.startswith('stage failed')]
            if name == 'segment' and reason and reason[-1] == 'stage failed: MPSUnavailable':
                raise Stopped('The Apple GPU is unavailable. Try again with --device cpu or STUDIO_DEVICE=cpu.')
            raise Stopped(f'Stopped while {label.lower()}: {reason[-1][14:] if reason else "error"}. '
                          'Check free space and memory; see README, "Troubleshooting".')
        lines = [ln for ln in out.decode(errors='replace').splitlines() if ln.startswith('{')]
        return json.loads(lines[-1]) if lines else {}

    def py(self, job, inputs=(), *, label=None, **request):
        request = dict(job=job, run=str(self.run), **request)
        cmd = [sys.executable, '-I', '-B', str(HERE / 'worker.py')]
        return self._go(job, cmd, inputs, json.dumps(request).encode() + b'\n', label=label)

    def blender(self, binary, mode):
        cmd = [str(binary), '-b', '--factory-startup', '--disable-autoexec', '--offline-mode',
               '-t', str(self.threads)]
        if mode != 'build':
            cmd.append(str(self.run / '06-scene' / f'Anatomy-{self.name}.blend'))
        cmd += ['--python-exit-code', '1', '--python', str(HERE / 'anatomy_scene.py'), '--', mode, str(self.run)]
        return self._go(mode, cmd, (Path(binary).resolve().parent,))

    @property
    def name(self):
        return json.loads((self.run / 'case.json').read_text())['name']


def clean_stale(root):
    """Remove workspaces of earlier builds that ended without cleaning up (and are not in use)."""
    for old in root.glob('build-*'):
        marker = old / '.studio-scratch'
        if old.is_symlink() or not old.is_dir() or not marker.is_file() or old.stat().st_uid != os.getuid():
            continue
        if (old / '.keep').exists():
            continue
        with marker.open('a') as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                continue
            shutil.rmtree(old, ignore_errors=True)


# ---------------------------------------------------------------- blender

def find_blender(arg):
    candidates = [arg, os.environ.get('STUDIO_BLENDER'), shutil.which('blender')]
    if DARWIN:
        candidates.append('/Applications/Blender.app/Contents/MacOS/Blender')
    else:
        candidates += sorted(map(str, Path.home().glob('Applications/blender-*/blender')), reverse=True)
        candidates += sorted(map(str, Path('/opt').glob('blender*/blender')), reverse=True)
    for c in candidates:
        if c and Path(c).is_file() and os.access(c, os.X_OK):
            return Path(c)
    if arg:
        raise Stopped(f'Blender not found at {arg}.')
    return None


def blender_version(binary):
    try:
        out = subprocess.run([str(binary), '-b', '--factory-startup', '--version'], capture_output=True,
                             text=True, timeout=120).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'Blender (\d+)\.(\d+)(?:\.(\d+))?', out)
    return tuple(int(x or 0) for x in m.groups()) if m else None


# ---------------------------------------------------------------- commands

def preflight(home, out):
    if shutil.disk_usage(private_dir(home)).free < MIN_FREE:
        raise Stopped(f'Free at least {MIN_FREE // 1024**3} GB on the drive holding {home}.')
    private_dir(out)


def print_rows(rows):
    for r in rows:
        if 'held' in r:
            say(f"  series {r['number']:>2}  {r['slices']:>5} slices   held: {r['held']}")
        else:
            sx, sy = r['spacing_mm']
            notes = ('   note: ' + '; '.join(r['notes'])) if r['notes'] else ''
            say(f"  series {r['number']:>2}  {r['slices']:>5} slices  {r['matrix'][0]}x{r['matrix'][1]}  "
                f"{sx:.2f} mm pixels  {r['length_mm']:.0f} mm long{notes}")


def choose(rows, number):
    eligible = [r for r in rows if 'token' in r]
    if not eligible:
        raise Stopped('No supported CT series in that folder (reasons above). See README, "Supported scans".')
    if number is None:
        if len(eligible) == 1:
            return eligible[0]
        best = max(eligible, key=lambda r: r['slices'])
        raise Stopped(f'Several series can be built. Choose one with --series N '
                      f'(series {best["number"]} has the most slices).')
    for r in rows:
        if r['number'] == number:
            if 'token' not in r:
                raise Stopped(f'Series {number} is held: {r["held"]}.')
            return r
    raise Stopped(f'There is no series {number}.')


def list_rows(home, folder, threads=2, allow_minor=False):
    """Series table for a folder: dicts with number, slices, and token (eligible) or held (reason)."""
    folder = existing_folder(folder)
    s = Session(private_dir(home), threads)
    try:
        return s.py('list', (folder,), folder=str(folder), allow_minor=allow_minor)['rows']
    finally:
        s.close(True)


def cmd_list(args):
    print_rows(list_rows(args.home, args.folder, args.threads, args.allow_minor))


def existing_folder(path):
    path = Path(path).expanduser()
    if path.is_symlink() or not path.is_dir():
        raise Stopped(f'{path} is not a folder.')
    return path.resolve()


def build(args, demo=False):
    home = private_dir(args.home)
    out = args.out.expanduser()
    preflight(home, out)
    name = args.name or ('Demo' if demo else 'Scan')
    if not NAME.fullmatch(name):
        raise Stopped('--name: 1-64 letters, digits, - or _ (it appears in file names).')
    engine = getattr(args, 'engine', 'totalseg')
    device = args.device or os.environ.get('STUDIO_DEVICE', 'cpu')
    if device not in SEGMENT_LABELS:
        raise Stopped('Choose cpu or mps for STUDIO_DEVICE.')
    if engine == 'totalseg' and device == 'mps' and not DARWIN:
        raise Stopped('Metal segmentation requires macOS. Use --device cpu.')
    if engine == 'totalseg' and not assets.check_models(weights_dir(home)):
        raise Stopped('Segmentation models are missing or changed. Run setup again (see README).')
    blender = None if args.no_blender else find_blender(args.blender)
    if blender:
        version = blender_version(blender)
        if not version or version[:2] < BLENDER_MIN:
            raise Stopped(f'Blender {".".join(map(str, BLENDER_MIN))} or newer is needed (found {version}). '
                          'Use --no-blender for the viewer only.')
    s = Session(home, args.threads, keep=args.keep_work)
    ok = False
    try:
        s.run.mkdir()
        if demo:
            s.py('fixture')
            folder = s.run / '00-source' / 'dicom'
        else:
            folder = existing_folder(args.folder)
            if folder == home or home.is_relative_to(folder) or folder.is_relative_to(home):
                raise Stopped('Choose a scan folder outside the app folder.')
        rows = s.py('list', (folder,), folder=str(folder), allow_minor=args.allow_minor)['rows']
        print_rows(rows)
        row = choose(rows, getattr(args, 'series', None))
        say(f"Building series {row['number']} as '{name}'. {NOTICE}")
        notes = s.py('import', (folder,), folder=str(folder), token=row['token'],
                     allow_minor=args.allow_minor).get('notes', [])
        kind = 'synthetic' if demo else ('public' if args.public_source else 'local')
        source = ('Fabricated test shapes, not a person.' if demo else
                  args.public_source or 'Your own scan. Private.')
        (s.run / 'case.json').write_text(json.dumps(dict(name=name, kind=kind, source=source)))
        (s.run / 'intake.json').write_text(json.dumps(dict(row={k: v for k, v in row.items() if k != 'token'},
                                                           notes=notes)))
        label = SEGMENT_LABELS[device] if engine == 'totalseg' else 'Using the fabricated shapes instead of the model'
        s.py('segment', engine=engine, device=device, label=label)
        result = finish(s, blender, args.render, notes, row, engine)
        dest = deliver(s, result, out)
        ok = True
    finally:
        s.close(ok)
    return dest


def finish(s, blender, render, notes, row, engine):
    for job in ('meshes', 'interior', 'viewer'):
        s.py(job)
    scene = dict(status='skipped (no Blender found; install Blender or pass --blender PATH)')
    if blender:
        try:
            s.py('atlas')
            s.blender(blender, 'build')
            s.blender(blender, 'verify')
            if render:
                s.blender(blender, 'render')
            scene = dict(status='ok', blender='.'.join(map(str, blender_version(blender))),
                         checks=json.loads((s.run / '06-scene' / 'verification' / 'reopen.json').read_text())['checks'])
        except Stopped as exc:
            say('   The Blender scene could not be finished; the viewer is still complete. ' + str(exc))
            scene = dict(status='failed', reason=str(exc))
    segs = json.loads((s.run / '02-segment' / 'labels.json').read_text())
    failed = sorted({**json.loads((s.run / '04-meshes' / 'meshes.json').read_text())['failed'],
                     **json.loads((s.run / '04-meshes' / 'interior.json').read_text())['failed']})
    viewer = json.loads((s.run / '07-dashboard' / 'dashboard.json').read_text())
    page = s.run / '07-dashboard' / viewer['file']
    if viewer['objects'] < 1 or viewer['sha256'] != assets.sha(page):
        raise Stopped('Viewer integrity check failed.')
    return dict(app_version=VERSION, created=datetime.datetime.now().isoformat(timespec='seconds'),
                case=json.loads((s.run / 'case.json').read_text()),
                series=dict(slices=row['slices'], matrix=row['matrix'], pixel_mm=row['spacing_mm'],
                            length_mm=row['length_mm']),
                notes=notes, engine=engine, device=segs.get('device'),
                structures=len(segs['table']), not_found=len(segs['not_found']),
                failed_surfaces=failed, viewer=dict(objects=viewer['objects'], triangles=viewer['triangles'],
                                                    bytes=viewer['bytes'], sha256=viewer['sha256']),
                scene=scene, seconds=s.timings, isolation=s.method or 'none (STUDIO_UNISOLATED=1)',
                disclaimer=NOTICE)


def deliver(s, result, out):
    name = result['case']['name']
    dest = out / f"{name}-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    dest.mkdir(mode=0o700, parents=True)
    src = s.run
    files = [(src / '07-dashboard' / f'Anatomy-{name}.html', dest / f'{name} viewer.html')]
    blend = src / '06-scene' / f'Anatomy-{name}.blend'
    has_scene = blend.exists()
    if has_scene:
        files.append((blend, dest / f'{name}.blend'))
    for png in sorted((src / '06-scene' / 'verification').glob('*.png')):
        files.append((png, dest / 'renders' / png.name))
    for a, b in files:
        b.parent.mkdir(mode=0o700, exist_ok=True)
        shutil.copy2(a, b) if s.keep else shutil.move(a, b)
        b.chmod(0o600)
    (dest / 'report.json').write_text(json.dumps(result, indent=2) + '\n')
    (dest / 'report.json').chmod(0o600)
    partial = result['failed_surfaces'] or result['scene']['status'] == 'failed'
    say(('Partial result: some parts failed (see report.json). ' if partial else 'Done. ') + f'Saved in {dest}')
    say(f"   {result['structures']} structures; viewer {result['viewer']['bytes'] / 1e6:.0f} MB"
        + (f"; Blender scene {name}.blend" if has_scene else '; no Blender scene'))
    say('   ' + NOTICE)
    return dest


def cmd_rebuild(args):
    work = existing_folder(args.work)
    if not (work / '.studio-scratch').is_file() or not (work / 'run' / '02-segment' / 'labels.json').is_file():
        raise Stopped('That is not a kept Anatomical Studio workspace.')
    home = private_dir(args.home)
    out = args.out.expanduser()
    preflight(home, out)
    blender = None if args.no_blender else find_blender(args.blender)
    s = Session(home, args.threads, keep=True, work=work)
    run = s.run
    for stale in ('04-meshes', '05-atlas', '06-scene', '07-dashboard'):
        shutil.rmtree(run / stale, ignore_errors=True)
    try:
        s.py('refine')
        segs = json.loads((run / '02-segment' / 'labels.json').read_text())
        intake = (json.loads((run / 'intake.json').read_text()) if (run / 'intake.json').exists() else
                  dict(row=dict(slices=None, matrix=None, spacing_mm=None, length_mm=None), notes=[]))
        result = finish(s, blender, args.render, intake['notes'], intake['row'], segs['engine'])
        return deliver(s, result, out)
    finally:
        s.lock.close()


def cmd_doctor(args):
    home = args.home
    good = True

    def line(ok, text):
        nonlocal good
        good &= ok is not False
        say(('  ok    ' if ok else '  --    ' if ok is None else '  FAIL  ') + text)
    say(f'Anatomical Studio {VERSION} on {platform.system()} {platform.machine()}, Python {platform.python_version()}')
    try:
        import torch, totalsegmentator, pydicom, skimage, scipy, nibabel  # noqa: F401
        line(True, f'software: torch {torch.__version__}, TotalSegmentator {totalsegmentator.__version__}'
             if hasattr(totalsegmentator, '__version__') else f'software: torch {torch.__version__}')
    except ImportError as exc:
        line(False, f'software missing ({exc.name}); run setup')
    line(assets.check_models(weights_dir(home)), f'segmentation models in {weights_dir(home)}')
    method = isolation()
    line(bool(method) or None if method != 'unshare' else True,
         f'network isolation: {method or "none available (install bubblewrap)"}'
         + (' (network only; writes not confined)' if method == 'unshare' else ''))
    b = find_blender(args.blender)
    v = blender_version(b) if b else None
    line(None if not b else bool(v and v[:2] >= BLENDER_MIN),
         f'Blender: {b} {".".join(map(str, v)) if v else ""}' if b else
         'Blender: not found (optional; viewer only). Pass --blender PATH or set STUDIO_BLENDER')
    if v and f'{v[0]}.{v[1]}' != BLENDER_TESTED:
        say(f'        tested with Blender {BLENDER_TESTED}; other versions may differ')
    free = shutil.disk_usage(home if home.exists() else Path.home()).free
    line(free >= MIN_FREE, f'free space {free / 1024**3:.0f} GB (need {MIN_FREE // 1024**3} GB)')
    try:
        mem = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 1024**3
        line(mem >= 15 or None, f'memory {mem:.0f} GB' + ('' if mem >= 15 else ' (16 GB or more recommended)'))
    except (ValueError, OSError):
        pass
    if not good:
        raise Stopped('Some checks failed (above).')


def main(argv=None):
    p = argparse.ArgumentParser(prog='studio', description=__doc__.split('\n\n')[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--version', action='version', version=VERSION)
    sub = p.add_subparsers(dest='cmd', required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--home', type=Path, default=default_home(), help='app data folder (models, workspaces)')
    common.add_argument('--threads', type=int, default=min(8, os.cpu_count() or 4))
    common.add_argument('--allow-minor', action='store_true',
                        help='build a scan whose recorded age is under 18 (the model is trained on adults)')
    out = argparse.ArgumentParser(add_help=False)
    out.add_argument('--out', type=Path, default=default_out(), help='where result folders go')
    out.add_argument('--blender', help='Blender executable (default: search)')
    out.add_argument('--no-blender', action='store_true', help='viewer only, no Blender scene')
    out.add_argument('--render', action='store_true', help='also render preview images in Blender (slow)')
    out.add_argument('--keep-work', action='store_true',
                     help='keep the workspace (decoded scan and masks) for `studio rebuild`')
    segmentation = argparse.ArgumentParser(add_help=False)
    segmentation.add_argument('--device', choices=SEGMENT_LABELS,
                              help='segmentation device: CPU or Apple GPU (default: STUDIO_DEVICE or cpu)')
    d = sub.add_parser('doctor', parents=[common], help='check the installation')
    d.add_argument('--blender')
    sub.add_parser('list', parents=[common], help='list CT series in a folder').add_argument('folder')
    b = sub.add_parser('build', parents=[common, out, segmentation], help='build one series')
    b.add_argument('folder')
    b.add_argument('--series', type=int, help='series number from `studio list`')
    b.add_argument('--name', help='short name used in titles and file names (default Scan)')
    b.add_argument('--public-source', metavar='CREDIT',
                   help='for public datasets: credit line shown in the viewer (marks the build as public)')
    m = sub.add_parser('demo', parents=[common, out, segmentation], help='fabricated test scan through the whole chain')
    m.add_argument('--engine', choices=('totalseg', 'truth'), default='totalseg',
                   help='truth: skip the model and use the fabricated shapes (fast smoke test)')
    m.add_argument('--name')
    m.set_defaults(public_source=None)
    r = sub.add_parser('rebuild', parents=[common, out], help='rebuild from a kept workspace')
    r.add_argument('work')
    args = p.parse_args(argv)
    os.umask(0o077)
    try:
        if args.cmd == 'doctor':
            return cmd_doctor(args)
        if args.cmd == 'list':
            return cmd_list(args)
        if args.cmd == 'build':
            return build(args)
        if args.cmd == 'demo':
            return build(args, demo=True)
        return cmd_rebuild(args)
    except Stopped as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit('Cancelled.')


if __name__ == '__main__':
    main()
