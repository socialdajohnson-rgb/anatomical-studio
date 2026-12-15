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
    78: 'synthetic_case', 79: 'install_plan',
    81: {16:'case_selection',17:'series_identity'},
    82: {17:'series_identity',29:'synthetic_case'},
    83: {18:'pixel_budget',29:'synthetic_case'},
    84: {26:'meter_check',30:'install_plan'},
    85: {17:'series_identity',18:'pixel_budget'},
    86: {19:'voxel_frame',29:'synthetic_case'},
    87: {19:'voxel_frame',23:'geometry_compare'},
    88: {19:'voxel_frame',22:'mask_overlap'},
    92: {20: 'restart_evidence', 31: 'freeze_state'},
    100: {16:'case_selection',17:'series_identity',18:'pixel_budget',29:'synthetic_case'},
    141: {29:'synthetic_case',112:'slice_order'},
    142: {112:'slice_order',114:'plane_samples'},
    143: {112:'slice_order',113:'rescale_bounds'},
    144: {18:'pixel_budget',113:'rescale_bounds'},
    145: {17:'series_identity',105:'review_eligibility'},
    146: {18:'pixel_budget',105:'review_eligibility'},
    147: {105:'review_eligibility',115:'coverage_flags'},
    148: {114:'plane_samples',115:'coverage_flags'},
    153: {31:'freeze_state',116:'case_stage'},
    158: {115:'coverage_flags',116:'case_stage'},
}


def load_tests(loader, tests, pattern):
    for n, modules in SUBJECTS.items():
        suite = importlib.import_module(f'opus_tests.as{n:03}')
        if isinstance(modules, str):
            modules = {'': modules}
        for idx, source in modules.items():
            setattr(suite, f'subject{idx}', importlib.import_module(source))
        if n == 100:
            suite.series_gate = importlib.import_module("series_gate")
        tests.addTests(loader.loadTestsFromModule(suite))
    return tests


if __name__ == '__main__':
    unittest.main()
