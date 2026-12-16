"""Display names, groups and colours for TotalSegmentator 'total' structures.

Colours are illustrative styling only (reversible), chosen so neighbours read apart.
"""
import json
import re

GROUPS = ('Skin and body outline', 'Skeletal system', 'Muscular system', 'Circulatory system',
          'Respiratory system', 'Digestive system', 'Lymphatic and immune system', 'Urinary and reproductive system',
          'Endocrine system', 'Nervous system', 'Other', 'Interior detail')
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
                 'portal-venous phase. Roth H. et al. (2016), doi:10.7937/K9/TCIA.2016.tNB1kqBU.'),
          'B1': 'TCIA Pancreas-CT v2 (CC BY 3.0), a second public subject. Abdominal CT. doi:10.7937/K9/TCIA.2016.tNB1kqBU.',
          'T1': 'TCIA LIDC-IDRI (CC BY 3.0), one public subject. Chest CT. doi:10.7937/K9/TCIA.2015.LO9QL9SX.',
          'H1': 'TCIA CMB-LCA (CC BY 4.0), one public subject. Chest CT (series filed under HEAD in the archive). doi:10.7937/3cx3-s132.',
          'R1': 'TCIA ACRIN-FLT-Breast (CC BY 3.0), one public subject. Chest CT from PET/CT. doi:10.7937/K9/TCIA.2017.ol20zmxg.',
          'P1': 'TCIA TCGA-PRAD (CC BY 3.0), one public subject. Male pelvis CT. doi:10.7937/K9/TCIA.2016.YXOGLM4Y.',
          'P2': 'TCIA CPTAC-UCEC (CC BY 4.0), one public subject. Female pelvis CT. doi:10.7937/K9/TCIA.2018.3R3JUISW.',
          'L1': 'TCIA CMB-MEL (CC BY 4.0), one public subject. Legs CT from whole-body PET/CT. doi:10.7937/gwsp-wh72.',
          'U1': 'TCIA Soft-tissue-Sarcoma (CC BY 3.0), one public subject. Arm CT from PET/CT. doi:10.7937/K9/TCIA.2015.7GO2GSKS.'}
_ORGANS = {
    'liver': (.50, .17, .13), 'spleen': (.47, .16, .30), 'kidney_left': (.74, .33, .27),
    'kidney_right': (.74, .33, .27), 'kidney_cyst_left': (.55, .78, .86), 'kidney_cyst_right': (.55, .78, .86),
    'pancreas': (.93, .72, .42), 'stomach': (.84, .52, .47), 'gallbladder': (.33, .58, .28),
    'esophagus': (.83, .57, .52), 'duodenum': (.90, .62, .47), 'small_bowel': (.93, .70, .58),
    'colon': (.78, .58, .42), 'urinary_bladder': (.94, .84, .40), 'prostate': (.74, .48, .58),
    'adrenal_gland_left': (.95, .78, .28), 'adrenal_gland_right': (.95, .78, .28),
    'thyroid_gland': (.70, .28, .38), 'trachea': (.68, .80, .85), 'brain': (.90, .74, .74),
    'spinal_cord': (.96, .90, .58), 'heart': (.68, .18, .22), 'body': (.88, .70, .60),
    'bone_unlabelled': (.86, .82, .70),
}


def vessel(name):
    """'artery', 'vein' or None, for vessel colouring inside the circulatory system."""
    if 'vein' in name or 'vena' in name:
        return 'vein'
    if 'artery' in name or name in ('aorta', 'brachiocephalic_trunk'):
        return 'artery'
    return None


def group(name):
    """Body system of a structure; this is the Blender collection and dashboard group."""
    if '__' in name:
        return 'Interior detail'
    if name == 'body':
        return 'Skin and body outline'
    if re.match(r'(vertebrae|rib)_|sternum|costal|hip_|sacrum|femur|humerus|scapula|clavicula|skull|bone_', name):
        return 'Skeletal system'
    if re.match(r'autochthon|iliopsoas|gluteus', name):
        return 'Muscular system'
    if vessel(name) or name.startswith(('heart', 'atrial')):
        return 'Circulatory system'
    if name.startswith(('lung', 'trachea')):
        return 'Respiratory system'
    if name in ('liver', 'stomach', 'pancreas', 'gallbladder', 'esophagus', 'duodenum', 'small_bowel', 'colon'):
        return 'Digestive system'
    if name == 'spleen':
        return 'Lymphatic and immune system'
    if name.startswith(('kidney', 'urinary', 'prostate')):
        return 'Urinary and reproductive system'
    if name.startswith(('adrenal', 'thyroid')):
        return 'Endocrine system'
    if name in ('brain', 'spinal_cord'):
        return 'Nervous system'
    return 'Other'


def colour(name):
    if '__' in name:
        return KINDS[name.split('__')[1]][1]
    if name in _ORGANS:
        return _ORGANS[name]
    g = vessel(name) or group(name)
    n = int((re.findall(r'\d+', name) or ['0'])[-1])
    shade = 1 - .06 * (n % 3)  # alternate neighbours (vertebrae, ribs)
    base = {'Skeletal system': (.90, .86, .76), 'Muscular system': (.62, .21, .19), 'artery': (.78, .10, .12),
            'vein': (.20, .30, .70), 'Circulatory system': (.68, .18, .22),
            'Respiratory system': (.88, .62, .64)}.get(g, (.70, .70, .70))
    if name.startswith('costal'):
        base = (.80, .86, .90)
    return tuple(round(c * shade, 4) for c in base)


def pretty(name):
    if '__' in name:
        organ, kind = name.split('__')
        return f'{pretty(organ)} · {KINDS[kind][0]}'
    if name == 'bone_unlabelled':
        return 'Bone and dense tissue (unlabelled)'
    text = name.replace('vertebrae_', 'vertebra ').replace('_', ' ')
    return text[0].upper() + text[1:]


KINDS_OF_RUN = ('local', 'public', 'synthetic')


def case_info(run):
    """Name, source text and kind of a run, from RUN/case.json (written by the studio at import).

    kind 'local': the user's own scan; 'public': a public dataset; 'synthetic': fabricated shapes.
    Older development runs without case.json fall back to the run folder name and SOURCE.
    """
    path = run / 'case.json'
    if path.exists():
        info = json.loads(path.read_text())
    else:
        name = run.name.split('.')[1]
        info = dict(name=name, source=SOURCE.get(name, name), kind='synthetic' if name.startswith('S') else 'public')
    name = str(info['name'])
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', name) or info.get('kind') not in KINDS_OF_RUN:
        raise ValueError('case.json: name must be 1-64 letters, digits, - or _; kind local, public or synthetic')
    return dict(name=name, source=str(info.get('source', '')), kind=info['kind'])
