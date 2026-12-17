#!/usr/bin/env bash
# Build the release zip on macOS or Linux using the installed app's Python.
#   PY=/path/to/python3.12 bash app/release.sh     ->  dist/AnatomicalStudio-VERSION.zip
# The zip holds code, locks, docs, tests and the fabricated sample only: no scan data, no models.
set -euo pipefail
umask 022
APP=$(cd "$(dirname "$0")" && pwd)
PY=${PY:?set PY to the installed Python 3.12 runtime}
VERSION=$(cat "$APP/VERSION")
NAME=AnatomicalStudio-$VERSION
DIST=${DIST:-"$(cd "$APP/.." && pwd)/dist"}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

echo "1/3 tests"
"$PY" -I -B -m unittest discover -s "$APP/tests" >"$work/tests.log" 2>&1 || { tail -30 "$work/tests.log"; exit 1; }
tail -n 3 "$work/tests.log"

echo "2/3 fabricated sample viewer"
STUDIO_HOME="$work/home" "$PY" -I -B "$APP/studio/studio.py" demo --engine truth --no-blender \
    --out "$work/out" --name Sample --threads 4 >/dev/null

echo "3/3 checksums and zip"
"$PY" -I -B - "$APP" "$DIST" "$NAME" "$work/out" <<'PYTHON'
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

app, dist, sample_dir = map(Path, (sys.argv[1], sys.argv[2], sys.argv[4]))
app = app.resolve()
name = sys.argv[3]
timestamp = int(subprocess.check_output(['git', 'log', '-1', '--format=%ct'], cwd=app))
zip_time = datetime.fromtimestamp(timestamp, timezone.utc).timetuple()[:6]
tracked = subprocess.check_output(['git', 'ls-files', '--cached', '-z', '--', '.'], cwd=app)

files = {}
for filename in sorted(filter(None, map(os.fsdecode, tracked.split(b'\0')))):
    if filename == 'release.sh':
        continue
    path = app / filename
    if path.is_symlink() or not path.resolve().is_relative_to(app) or not path.is_file():
        raise SystemExit(f'Expected a regular tracked file in the app: {filename}')
    files[filename] = path.read_bytes()

sample, = sample_dir.glob('Sample-*/Sample viewer.html')
sample_data = sample.read_bytes()
if any(canary in sample_data for canary in (b'TEST_ID_823759', b'CANARY_3916')):
    raise SystemExit('canary identifier found in sample')
files['examples/Try the viewer.html'] = sample_data
files['SHA256SUMS'] = ''.join(
    f'{hashlib.sha256(data).hexdigest()}  {filename}\n' for filename, data in sorted(files.items())
).encode('utf-8')

dist.mkdir(parents=True, exist_ok=True)
archive_name = f'{name}.zip'
with tempfile.TemporaryDirectory(dir=dist) as tmp:
    archive = Path(tmp) / archive_name
    with ZipFile(archive, 'w') as output:
        for filename, data in sorted(files.items()):
            entry = ZipInfo(f'{name}/{filename}', zip_time)
            mode = 0o755 if filename in ('Start.command', 'studio.sh') else 0o644
            entry.create_system = 3  # Unix permissions, including the executable launchers.
            entry.external_attr = (stat.S_IFREG | mode) << 16
            output.writestr(entry, data, compress_type=ZIP_DEFLATED)
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    checksum = f'{digest}  {archive_name}\n'
    checksum_path = archive.with_suffix('.zip.sha256')
    checksum_path.write_text(checksum, encoding='ascii')
    archive.replace(dist / archive_name)
    checksum_path.replace(dist / checksum_path.name)
    print(checksum, end='')
PYTHON
