"""Run only integrated test modules against explicitly bound local implementations."""
import importlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.extend([str(ROOT/'tools'), str(ROOT/'checks')])
SUBJECTS = {
    65: 'meter_check', 66: 'case_selection', 67: 'series_identity',
    68: 'pixel_budget', 69: 'voxel_frame', 70: 'restart_evidence',
    72: 'mask_overlap', 73: 'geometry_compare', 80: 'freeze_state',
    92: {20: 'restart_evidence', 31: 'freeze_state'},
}


def load_tests(loader, tests, pattern):
    for n, modules in SUBJECTS.items():
        suite = importlib.import_module(f'opus_tests.as{n:03}')
        if isinstance(modules, str):
            modules = {'': modules}
        for idx, source in modules.items():
            setattr(suite, f'subject{idx}', importlib.import_module(source))
        tests.addTests(loader.loadTestsFromModule(suite))
    return tests


if __name__ == '__main__':
    unittest.main()
