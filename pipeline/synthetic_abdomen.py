"""Synthetic CT case S1: a fabricated DICOM series for the per-case runner.

No patient data and no anatomy. Three smooth solids occupy the label slots the pipeline
uses for real cases (kidney_left, kidney_right, spleen) so every stage runs unchanged.
They sit on the expected sides in the DICOM patient frame (LPS: +x patient left,
+y posterior, +z superior) and are deliberately asymmetric: each "kidney" has a notch on
its medial side, and the "spleen" slot has a separate small island. A side swap,
reflection, scale or slice-order error therefore moves a centroid or changes a volume.

truth.json holds the expected centroid and volume of each solid, computed by sampling
the analytic fields on a 0.5 mm grid that is independent of the scan grid.
"""
import json
import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian

LABELS = ('kidney_left', 'kidney_right', 'spleen')
COLS, ROWS, SLICES = 160, 140, 90
PIXEL = (1.9, 2.1)          # DICOM PixelSpacing: row spacing (y), column spacing (x)
STEP = 2.5                  # slice spacing, z ascending
ORIGIN = (-167.0, -130.0, -92.5)  # LPS mm of the first voxel centre
HU = dict(air=-1000, body=30, spine=420, kidney_left=165, kidney_right=165, spleen=115, tube=215)


def _rot(x, y, angle, cx, cy):
    c, s = np.cos(angle), np.sin(angle)
    u, v = x - cx, y - cy
    return c * u + s * v, -s * u + c * v


def inside(label, x, y, z):
    """Boolean field in LPS mm."""
    if label in ('kidney_left', 'kidney_right'):
        side = 1 if label == 'kidney_left' else -1
        cx, cy, cz = 74.0 * side, 56.0, (0.0 if side == 1 else -14.0)
        u, v = _rot(x, y, np.radians(18) * side, cx, cy)
        body = (u / 27) ** 2 + (v / 21) ** 2 + ((z - cz) / 54) ** 2 < 1
        notch = (x - (cx - 25 * side)) ** 2 + (y - cy) ** 2 + ((z - cz) / 1.6) ** 2 < 13 ** 2
        return body & ~notch
    if label == 'spleen':
        u, v = _rot(x, y, np.radians(-32), 98.0, 26.0)
        main = (u / 24) ** 2 + (v / 52) ** 2 + ((z - 84) / 42) ** 2 < 1
        island = (x - 66) ** 2 + (y + 30) ** 2 + (z - 50) ** 2 < 7.5 ** 2
        return main | island
    raise KeyError(label)


def grid():
    """Voxel-centre LPS coordinates broadcast as (z, y, x)."""
    k, r, c = np.ogrid[0:SLICES, 0:ROWS, 0:COLS]
    return (ORIGIN[0] + PIXEL[1] * c, ORIGIN[1] + PIXEL[0] * r, ORIGIN[2] + STEP * k)


def volume():
    x, y, z = grid()
    hu = np.full((SLICES, ROWS, COLS), HU['air'], np.int16)
    hu[np.broadcast_to((x / 160) ** 2 + (y / 122) ** 2 < 1, hu.shape)] = HU['body']
    hu[np.broadcast_to(x ** 2 + (y - 62) ** 2 < 17 ** 2, hu.shape)] = HU['spine']
    truth = {}
    for label in LABELS:
        m = inside(label, x, y, z)
        hu[m] = HU[label]
        truth[label] = m
    # A brighter tube inside the left-kidney solid: interior detail with unchanged labels.
    tube = ((x - 78) ** 2 + (y - 56) ** 2 < 6 ** 2) & (abs(z) < 30)
    hu[tube & truth['kidney_left']] = HU['tube']
    return hu, truth


def expectations(step=0.5):
    """Centroid (LPS mm) and volume (mm3) per label from a fine grid, not the scan grid."""
    out = {}
    for label in LABELS:
        x = np.arange(-160, 160, step)[None, None, :]
        y = np.arange(-60, 120, step)[None, :, None]
        z = np.arange(-80, 130, step)[:, None, None]
        m = inside(label, x, y, z)
        n = int(m.sum())
        out[label] = dict(volume_mm3=n * step ** 3,
                          centroid_lps=[float((np.broadcast_to(a, m.shape)[m]).mean()) for a in (x, y, z)])
    return out


def write_series(dest, seed=629):
    """Write one shuffled DICOM file per slice into an empty directory; return the count."""
    hu, _ = volume()
    files = []
    for k in range(SLICES):
        d = Dataset()
        d.file_meta = FileMetaDataset()
        d.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        d.SOPClassUID = CTImageStorage
        d.SOPInstanceUID = f'2.25.62900{k:04d}'
        d.StudyInstanceUID = '2.25.629001'
        d.SeriesInstanceUID = '2.25.629002'
        d.FrameOfReferenceUID = '2.25.629003'
        d.Modality, d.PatientAge = 'CT', '040Y'  # fictitious, satisfies the adult gate
        d.ImagePositionPatient = [ORIGIN[0], ORIGIN[1], ORIGIN[2] + STEP * k]
        d.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        d.PixelSpacing, d.SliceThickness = list(PIXEL), STEP
        d.Rows, d.Columns = ROWS, COLS
        d.SamplesPerPixel, d.PhotometricInterpretation = 1, 'MONOCHROME2'
        d.BitsAllocated = d.BitsStored = 16
        d.HighBit, d.PixelRepresentation = 15, 1
        d.RescaleSlope, d.RescaleIntercept = 1, 0
        d.PixelData = hu[k].astype('<i2').tobytes()
        files.append(d)
    order = np.random.default_rng(seed).permutation(SLICES)
    for n, k in enumerate(order):
        pydicom.dcmwrite(dest / f'IM{n:04d}.dcm', files[k], enforce_file_format=True)
    return SLICES


def write_case(dest):
    count = write_series(dest / 'dicom')
    _, truth = volume()
    np.savez_compressed(dest / 'truth_labels.npz', **truth)
    (dest / 'truth.json').write_text(json.dumps(dict(
        case='S1', synthetic=True, slices=count, labels=list(LABELS),
        frame='LPS mm', expected=expectations()), indent=2) + '\n')
    return count
