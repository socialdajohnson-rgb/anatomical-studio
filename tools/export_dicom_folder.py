"""Write a verified public case as a plain DICOM folder (private/studio-test/dicom/CASE) for app tests.

Usage (metadata env): export_dicom_folder.py CASE...   Files are named by content hash, in no order.
Public data only; the folder stays in Git-ignored private/ and is never shared.
"""
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'pipeline')]
import case_run  # noqa: E402
import fetch_series  # noqa: E402

for case in sys.argv[1:]:
    raw = case_run._a1_series()[0] if case == 'A1' else fetch_series.series(case)[0]
    dest = ROOT / 'private' / 'studio-test' / 'dicom' / case
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    for data in raw:
        (dest / (hashlib.sha256(data).hexdigest()[:20] + '.dcm')).write_bytes(data)
    print(case, len(raw), 'files')
