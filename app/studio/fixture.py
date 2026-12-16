"""Fabricated DICOM series for the demo and tests: synthetic shapes, canary identifiers.

The canary strings must never appear in any output; tests search every output file for them.
"""
from pathlib import Path
import sys
import numpy as np
import pydicom

sys.path.insert(0, str(Path(__file__).resolve().parent))
import synthetic_abdomen as synth

CANARY_ID = 'TEST_ID_823759'
CANARY_NAME = 'FICTIONAL^CANARY_3916'


def make(dest):
    folder = dest / 'dicom'
    folder.mkdir(parents=True)
    synth.write_series(folder)
    for path in folder.iterdir():
        ds = pydicom.dcmread(path)
        ds.PatientID = CANARY_ID
        ds.PatientName = CANARY_NAME
        ds.BurnedInAnnotation = 'NO'
        ds.save_as(path, enforce_file_format=True)
    _, truth = synth.volume()
    np.savez_compressed(dest / 'truth_labels.npz', **truth)


if __name__ == '__main__':
    make(Path(sys.argv[1]))
