"""Local DICOM folder intake: find CT series, check them, and import one chosen series.

Nothing here reads the network. Only fixed, non-identifying reasons and counts leave this module;
patient identifiers stay inside the run. Every file is re-read and re-hashed at import, so the
series imported is byte-for-byte the series that was listed.

Policy (decision 11, own-data product): absent privacy declarations (burned-in text, recognisable
features) and an absent age are recorded as notes, not refusals. A recorded age under 18 is held
unless allow_minor is set, because the segmentation model is trained on adult CT.
"""
from collections import defaultdict
import hashlib
import os
import stat
from io import BytesIO
import json
from pathlib import Path
import sys
import warnings

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pydicom
import scan_core
from pixel_budget import pixel_budget
from series_gate import gate

MAX_FILES = 20000
MAX_BYTES = 8 * 1024**3
MAX_SERIES = 3 * 1024**3 // 2
MAX_SLICES = 2000
TAGS = ['Modality', 'SeriesInstanceUID', 'StudyInstanceUID', 'BurnedInAnnotation',
        'RecognizableVisualFeatures', 'SOPClassUID']


class Held(Exception):
    """Only fixed, non-identifying reasons may cross the worker boundary."""


def check(ok, reason):
    if not ok:
        raise Held(reason)


def read_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        check(stat.S_ISREG(info.st_mode) and info.st_size <= scan_core.MAX_OBJECT, 'invalid file')
        data = stream.read(scan_core.MAX_OBJECT + 1)
        check(len(data) == info.st_size, 'input changed')
        return data


def walk(root):
    check(root.is_dir() and not root.is_symlink(), 'invalid folder')
    pending = [root]
    total = count = 0
    while pending:
        folder = pending.pop()
        for path in folder.iterdir():
            count += 1
            check(count <= MAX_FILES, 'folder limit')
            check(not path.is_symlink(), 'symlink')
            if path.is_dir():
                pending.append(path)
                continue
            check(path.is_file(), 'special file')
            size = path.stat().st_size
            total += size
            check(total <= MAX_BYTES, 'folder too large (over 8 GB)')
            if size > scan_core.MAX_OBJECT:
                continue  # multi-frame objects, videos, installers: not single-slice CT
            with path.open('rb') as stream:
                stream.seek(128)
                if stream.read(4) != b'DICM':
                    continue  # not a DICOM Part 10 file (viewer software, notes, DICOMDIR parts)
            yield path


# Fixed texts for scan_core's reason codes. Only these, never exception text, reach the user.
REASONS = {'syntax': 'compressed or unsupported transfer syntax (convert to uncompressed DICOM)',
           'ct_class': 'not a single-frame CT image', 'pixel_length': 'pixel data is not 16-bit',
           'pixel_shape': 'pixel data does not match its matrix', 'sample_mismatch': 'pixel data could not be read exactly',
           'requires_oblique_review': 'tilted or oblique slices', 'inconsistent_axes': 'slice orientation varies',
           'grid': 'slices are not evenly spaced in one stack', 'spacing': 'pixel spacing varies or is invalid',
           'size': 'file too large', 'range': 'pixel values out of range', 'empty_transform': 'missing rescale values',
           'file_identity': 'inconsistent file identity', 'vector': 'malformed geometry fields',
           'integer': 'malformed image fields', 'string': 'malformed text fields', 'image_type': 'malformed image type'}


def validate(entries, allow_minor=False):
    check(3 <= len(entries) <= MAX_SLICES, 'slice count')
    check(sum(path.stat().st_size for path, _ in entries) <= MAX_SERIES, 'series too large')
    headers, hashes, notes = [], [], set()
    for path, meta in entries:
        data = read_file(path)
        # Inspect the privacy flags in the exact bytes used for the selection digest.
        current = pydicom.dcmread(BytesIO(data), stop_before_pixels=True, specific_tags=TAGS)
        burned = current.get('BurnedInAnnotation')
        if burned != 'NO':
            notes.add('burned-in text present' if burned == 'YES' else 'burned-in text not declared')
        if current.get('RecognizableVisualFeatures', 'NO') != 'NO':
            notes.add('may include recognisable features')
        h = scan_core.header(data)
        check(h.get('StudyInstanceUID') and h.get('FrameOfReferenceUID'), 'missing frame or study')
        check(h.get('SeriesInstanceUID') == meta.SeriesInstanceUID and
              h['StudyInstanceUID'] == meta.StudyInstanceUID, 'series changed')
        check(not {'LOCALIZER', 'SCOUT'}.intersection(str(v).upper().strip() for v in h.get('ImageType', [])), 'scout')
        headers.append(h)
        hashes.append(hashlib.sha256(data).digest())
    check(len({h.get('PatientID') for h in headers}) == 1, 'mixed subjects')
    decision = gate(headers, len(headers))
    reasons = list(decision['reasons'])
    if 'not an adult record' in reasons:
        check(allow_minor, 'recorded age under 18 (model trained on adult CT)')
        notes.add('recorded age under 18')
    if 'age unknown or inconsistent' in reasons:
        notes.add('age not recorded')
    reasons = [r for r in reasons if r not in ('not an adult record', 'age unknown or inconsistent')]
    if reasons:
        raise Held('; '.join(reasons))  # fixed geometry texts from series_gate, no identifiers
    check(pixel_budget(headers, scan_core.SYNTAXES, 4 * 1024**3)['ok'], 'pixel format or size')
    try:
        scan_core.geometry(headers)
    except ValueError:
        raise Held('tilted or irregular series') from None
    token = hashlib.sha256(b''.join(sorted(hashes))).hexdigest()
    return headers, hashes, token, sorted(notes)


def catalog(root, allow_minor=False):
    groups = defaultdict(list)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')  # vendor tags often warn; values used are re-checked strictly
        for path in walk(root):
            try:
                meta = pydicom.dcmread(path, stop_before_pixels=True, specific_tags=TAGS)
            except Exception:
                continue
            if meta.get('Modality') != 'CT':
                continue
            check(meta.get('SeriesInstanceUID') and meta.get('StudyInstanceUID'), 'missing identifiers')
            groups[(meta.StudyInstanceUID, meta.SeriesInstanceUID)].append((path, meta))
    check(groups, 'no CT series')
    rows = []
    for n, key in enumerate(sorted(groups), 1):
        entries = groups[key]
        row = dict(number=n, slices=len(entries))
        try:
            headers, hashes, token, notes = validate(entries, allow_minor)
            h = headers[0]
            order = scan_core.geometry(headers)[0]
            first, last = (headers[order[i]]['ImagePositionPatient'] for i in (0, -1))
            span = float(np.linalg.norm(np.subtract(last, first)))
            row.update(token=token, matrix=[h['Rows'], h['Columns']], notes=notes,
                       spacing_mm=[round(float(v), 3) for v in h['PixelSpacing']], length_mm=round(span, 1))
            rows.append((row, entries, headers, hashes))
        except Held as exc:
            rows.append((dict(row, held=str(exc)), [], [], []))
        except ValueError as exc:
            rows.append((dict(row, held=REASONS.get(str(exc), 'unsupported DICOM content')), [], [], []))
        except Exception:
            rows.append((dict(row, held='unsupported DICOM content'), [], [], []))
    return rows


def ingest(root, run, token, allow_minor=False):
    choices = [r for r in catalog(root, allow_minor) if r[0].get('token') == token]
    check(len(choices) == 1, 'selection changed')
    row, entries, headers, hashes = choices[0]
    raw = []
    for (path, _), expected in zip(entries, hashes):
        data = read_file(path)
        check(hashlib.sha256(data).digest() == expected, 'input changed')
        raw.append(data)
    out = scan_core.import_stack(run, raw, headers, row['token'])
    out['notes'] = row['notes']
    return out
