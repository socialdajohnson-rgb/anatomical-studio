"""Display names, groups and colours for TotalSegmentator 'total' structures.

Colours are illustrative styling only (reversible), chosen so neighbours read apart.
"""
import re

GROUPS = ('Body surface', 'Skeleton', 'Muscles', 'Arteries', 'Veins', 'Heart and lungs', 'Digestive',
          'Urinary and reproductive', 'Glands', 'Nervous system', 'Other', 'Interior detail')
KINDS = {'bright': ('brighter interior', (1.0, .80, .42)), 'dark': ('darker interior', (.10, .30, .42)),
         'dense': ('dense interior', (.80, .26, .30))}
# Tissue bands for colouring the CT on section planes: (name, lowest HU, linear RGB).
# Bands are by intensity only; contrast-bright tissue and bone can overlap in HU.
TISSUES = (('Air', -1024, (.02, .02, .03)), ('Lung', -900, (.50, .64, .78)),
           ('Partial air (lung edge, gas mix)', -500, (.32, .36, .42)), ('Fat', -190, (.96, .80, .38)),
           ('Soft tissue and muscle', -30, (.72, .28, .26)), ('Contrast-bright tissue', 150, (.96, .52, .52)),
           ('Bone and dense calcium', 400, (.95, .93, .85)))
SOURCE = {'S1': 'Synthetic case S1: fabricated shapes, not anatomy.',
          'A1': ('TCIA Pancreas-CT v2 (CC BY 3.0), one public subject. Contrast-enhanced abdominal CT, '
                 'portal-venous phase. Roth H. et al. (2016), doi:10.7937/K9/TCIA.2016.tNB1kqBU.')}
_ORGANS = {
    'liver': (.50, .17, .13), 'spleen': (.47, .16, .30), 'kidney_left': (.74, .33, .27),
    'kidney_right': (.74, .33, .27), 'kidney_cyst_left': (.55, .78, .86), 'kidney_cyst_right': (.55, .78, .86),
    'pancreas': (.93, .72, .42), 'stomach': (.84, .52, .47), 'gallbladder': (.33, .58, .28),
    'esophagus': (.83, .57, .52), 'duodenum': (.90, .62, .47), 'small_bowel': (.93, .70, .58),
    'colon': (.78, .58, .42), 'urinary_bladder': (.94, .84, .40), 'prostate': (.74, .48, .58),
    'adrenal_gland_left': (.95, .78, .28), 'adrenal_gland_right': (.95, .78, .28),
    'thyroid_gland': (.70, .28, .38), 'trachea': (.68, .80, .85), 'brain': (.90, .74, .74),
    'spinal_cord': (.96, .90, .58), 'heart': (.68, .18, .22), 'body': (.88, .70, .60),
}


def group(name):
    if '__' in name:
        return 'Interior detail'
    if name == 'body':
        return 'Body surface'
    if re.match(r'(vertebrae|rib)_|sternum|costal|hip_|sacrum|femur|humerus|scapula|clavicula|skull', name):
        return 'Skeleton'
    if re.match(r'autochthon|iliopsoas|gluteus', name):
        return 'Muscles'
    if 'vein' in name or 'vena' in name:
        return 'Veins'
    if 'artery' in name or name in ('aorta', 'brachiocephalic_trunk'):
        return 'Arteries'
    if name.startswith(('heart', 'lung', 'atrial', 'trachea')):
        return 'Heart and lungs'
    if name in ('liver', 'stomach', 'pancreas', 'gallbladder', 'esophagus', 'duodenum', 'small_bowel', 'colon',
                'spleen'):
        return 'Digestive'
    if name.startswith(('kidney', 'urinary', 'prostate')):
        return 'Urinary and reproductive'
    if name.startswith(('adrenal', 'thyroid')):
        return 'Glands'
    if name in ('brain', 'spinal_cord'):
        return 'Nervous system'
    return 'Other'


def colour(name):
    if '__' in name:
        return KINDS[name.split('__')[1]][1]
    if name in _ORGANS:
        return _ORGANS[name]
    g = group(name)
    n = int((re.findall(r'\d+', name) or ['0'])[-1])
    shade = 1 - .06 * (n % 3)  # alternate neighbours (vertebrae, ribs)
    base = {'Skeleton': (.90, .86, .76), 'Muscles': (.62, .21, .19), 'Arteries': (.78, .10, .12),
            'Veins': (.20, .30, .70), 'Heart and lungs': (.88, .62, .64)}.get(g, (.70, .70, .70))
    if name.startswith('costal'):
        base = (.80, .86, .90)
    return tuple(round(c * shade, 4) for c in base)


def pretty(name):
    if '__' in name:
        organ, kind = name.split('__')
        return f'{pretty(organ)} · {KINDS[kind][0]}'
    text = name.replace('vertebrae_', 'vertebra ').replace('_', ' ')
    return text[0].upper() + text[1:]
