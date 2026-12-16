"""Repeatability of two runs of one case, per the plan's pass rule.

Usage: case_compare.py RUN_A RUN_B. For each structure: Dice >= 0.999 on the shared scan
grid, and all six bounding faces of every raw mesh within 0.5 mm. Prints the worst values.
"""
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
import slicer_seg  # noqa: E402


def main(a, b):
    sa, fa = slicer_seg.read(a / '03-masks' / 'Segmentation.seg.nrrd')
    sb, fb = slicer_seg.read(b / '03-masks' / 'Segmentation.seg.nrrd')
    ok = np.allclose(fa, fb, rtol=0, atol=1e-6) and [n for n, _, _ in sa] == [n for n, _, _ in sb]
    report = dict(same_grid=bool(ok), structures={})
    for (name, _, ma), (_, _, mb) in zip(sa, sb):
        dice = 2 * np.logical_and(ma, mb).sum() / (ma.sum() + mb.sum())
        report['structures'][name] = dict(dice=float(dice))
        ok &= dice >= .999
    ma = {r['object']: r for r in json.loads((a / '04-meshes' / 'meshes.json').read_text())['meshes']}
    mb = {r['object']: r for r in json.loads((b / '04-meshes' / 'meshes.json').read_text())['meshes']}
    ok &= set(ma) == set(mb)
    worst = 0.0
    for obj in sorted(set(ma) & set(mb)):
        d = float(np.abs(np.array(ma[obj]['bounds_ras']) - np.array(mb[obj]['bounds_ras'])).max())
        worst = max(worst, d)
        report['structures'].setdefault(ma[obj]['label'], {})[obj + '_bounds_mm'] = d
        report['structures'][ma[obj]['label']][obj + '_identical'] = ma[obj]['sha256'] == mb[obj]['sha256']
    ok &= worst <= .5
    report.update(worst_bounds_mm=worst, passed=bool(ok))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()))
