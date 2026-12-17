"""One-time setup: pinned Python packages and segmentation models into the app data folder.

    python3.12 install.py HOME [--wheels DIR] [--models-from DIR]

Linux x86_64: creates HOME/runtime (a virtual environment of this Python 3.12) and installs the
114 packages in locks/linux-x86_64-cpu.lock, every file checked against its SHA-256. Without
--wheels the files come from PyPI and the PyTorch CPU index; with --wheels DIR nothing is downloaded.
macOS arm64: installs locks/macos-arm64.json into the running Python (the private runtime that
Start.command prepared), each file downloaded over HTTPS and hash-checked.
Models: the six TotalSegmentator v2 'total' archives (about 1.3 GB) from the project's GitHub
release, or, with --models-from DIR, copied from an existing weights folder; every file is checked.

This is the only step that uses the network. Building scans never does.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'studio'))
import assets  # noqa: E402

LOCKS = APP / 'locks'
LINUX_LOCK = LOCKS / 'linux-x86_64-cpu.lock'
MAC_LOCK = LOCKS / 'macos-arm64.json'
ALLOWED = ('https://files.pythonhosted.org/',
           'https://github.com/wasserth/TotalSegmentator/releases/download/v2.0.0-weights/')
IMPORT_TEST = ('import torch, torchvision, scipy, skimage, nibabel, pydicom, SimpleITK; '
               'from totalsegmentator.python_api import totalsegmentator; '
               'from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor')


def say(*parts):
    print(*parts, flush=True)


def stamp():
    """Identity of this setup: changes whenever a lock file changes."""
    lock = MAC_LOCK if sys.platform == 'darwin' else LINUX_LOCK
    return assets.sha(lock)[:16] + '-' + assets.sha(LOCKS / 'models.json')[:16]


def runtime_python(home):
    if sys.platform == 'darwin':
        return Path(sys.executable)
    return home / 'runtime' / 'bin' / 'python'


def fetch(folder, item):
    path = folder / item['file']
    if assets.valid(path, item):
        return path
    if path.parent != folder or not item['url'].startswith(ALLOWED):
        raise ValueError('unexpected asset')
    with tempfile.TemporaryDirectory(dir=folder) as d:
        tmp = Path(d) / 'payload'
        subprocess.run(['curl', '-q', '--fail', '--silent', '--show-error', '--location', '--proto', '=https',
                        '--proto-redir', '=https', '--retry', '2', '--retry-all-errors',
                        '--connect-timeout', '30', '--max-time', '1800',
                        '--max-filesize', str(item['size']), '-o', str(tmp), item['url']], check=True)
        if not assets.valid(tmp, item):
            raise ValueError('asset checksum')
        tmp.replace(path)
    return path


def packages_linux(home, wheels):
    if sys.version_info[:2] != (3, 12):
        raise SystemExit('Setup needs Python 3.12 (the packages are pinned for it). Run it with python3.12.')
    venv = home / 'runtime'
    py = venv / 'bin' / 'python'
    if not py.exists():
        # ensurepip installs the pip bundled with Python itself: no download.
        if subprocess.run([sys.executable, '-m', 'venv', str(venv)]).returncode:
            shutil.rmtree(venv, ignore_errors=True)
            raise SystemExit('Could not create a Python environment. On Debian or Ubuntu: '
                             'sudo apt install python3.12-venv, then run setup again.')
    pip = [str(py), '-I', '-m', 'pip', '--disable-pip-version-check']
    source = (['--no-index'] + [arg for w in wheels for arg in ('--find-links', str(w))] if wheels else
              ['--index-url', 'https://pypi.org/simple', '--extra-index-url', 'https://download.pytorch.org/whl/cpu'])
    env = dict(os.environ, PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_NO_INPUT='1',
               TMPDIR=str(home / 'tmp'))
    (home / 'tmp').mkdir(mode=0o700, exist_ok=True)
    subprocess.run(pip + ['install', '--no-cache-dir', '--no-deps', '--only-binary=:all:', '--require-hashes',
                          '--quiet', *source, '-r', str(LINUX_LOCK)], check=True, env=env)
    subprocess.run(pip + ['check'], check=True, env=env)
    shutil.rmtree(home / 'tmp', ignore_errors=True)


def packages_mac(home):
    cache = home / 'downloads'
    cache.mkdir(exist_ok=True)
    if cache.is_symlink():
        raise ValueError('cache location')
    wheels = json.loads(MAC_LOCK.read_bytes())['wheels']
    with ThreadPoolExecutor(max_workers=4) as pool:
        files = list(pool.map(lambda item: fetch(cache, item), wheels))
    pip = [sys.executable, '-I', '-B', '-m', 'pip', '--isolated', '--disable-pip-version-check']
    subprocess.run(pip + ['install', '--no-index', '--no-cache-dir', '--no-deps', '--no-compile',
                          '--only-binary=:all:', '--quiet', *map(str, files)], check=True)
    subprocess.run(pip + ['check'], check=True)
    return files


def stage_model(archive, model, dest):
    if not assets.valid(archive, model):
        raise ValueError('model archive mismatch')
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        for member, expected in model['members'].items():
            path = dest / member
            if not path.resolve().is_relative_to(dest.resolve()) or names.count(member) != 1:
                raise ValueError('unexpected file')
            entry = z.getinfo(member)
            if entry.file_size != expected['size']:
                raise ValueError('size mismatch')
            path.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as src, path.open('xb') as out:
                shutil.copyfileobj(src, out)
            if not assets.valid(path, expected):
                raise ValueError('model component mismatch')


def models(home, source):
    dest = home / 'weights-v1'
    if assets.check_models(dest):
        return
    archives = []
    with tempfile.TemporaryDirectory(dir=home) as temp:
        staged = Path(temp) / 'weights'
        if source:
            if not assets.check_models(source):
                raise SystemExit(f'{source} does not hold the pinned model files.')
            for member, _ in assets.model_members():
                target = staged / member
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / member, target)
        else:
            cache = home / 'downloads'
            cache.mkdir(exist_ok=True)
            for i, item in enumerate(assets.MODELS, 1):
                say(f'         model {i} of {len(assets.MODELS)}')
                archive = fetch(cache, item)
                stage_model(archive, item, staged)
                archives.append(archive)
        if dest.exists():
            dest.rename(Path(temp) / 'old')
        staged.rename(dest)
    if not assets.check_models(dest):
        raise RuntimeError('incomplete model files')
    for archive in archives:
        archive.unlink()


def install(home, wheels=None, models_from=None):
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if home.is_symlink() or home.stat().st_uid != os.getuid():
        raise SystemExit('The app data folder must be a folder you own.')
    lock = (home / 'setup.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if shutil.disk_usage(home).free < 8 * 1024**3:
        raise SystemExit('Setup needs about 8 GB free.')
    say('1 of 3   Installing pinned packages' + (' from local wheel folders' if wheels else ' (download, about 1 GB)'))
    cached_wheels = []
    if sys.platform == 'darwin':
        cached_wheels = packages_mac(home)
    else:
        packages_linux(home, wheels)
    say('2 of 3   Preparing segmentation models' + ('' if models_from else ' (download, about 1.3 GB)'))
    models(home, models_from)
    say('3 of 3   Checking the installation')
    subprocess.run([str(runtime_python(home)), '-I', '-B', '-c', IMPORT_TEST], check=True)
    (home / 'installed').write_text(stamp() + '\n')
    for path in cached_wheels:
        path.unlink(missing_ok=True)
    say('Setup complete. Building scans needs no network.')


def installed(home):
    try:
        return (home / 'installed').read_text().strip() == stamp() and runtime_python(home).exists()
    except OSError:
        return False


if __name__ == '__main__':
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('home', type=Path)
    p.add_argument('--wheels', type=Path, action='append',
                   help='install offline from this folder of wheel files (repeatable)')
    p.add_argument('--models-from', type=Path, help='copy models from this verified weights folder')
    p.add_argument('--check', action='store_true', help='exit 0 if setup is complete and current')
    a = p.parse_args()
    if a.check:
        sys.exit(0 if installed(a.home) else 1)
    try:
        install(a.home.expanduser().resolve(), a.wheels, a.models_from)
    except subprocess.CalledProcessError as error:
        sys.exit(f'Setup stopped at an external step (exit {error.returncode}). Check connectivity and free space, '
                 'then run setup again; finished parts are kept.')
    except BlockingIOError:
        sys.exit('Setup is already running.')
