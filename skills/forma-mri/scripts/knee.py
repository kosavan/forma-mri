"""Conservative DICOM routing for local single-knee slice selection."""
from collections import defaultdict
import re
import numpy as np


_KNEE = re.compile(r'\b(?:KNEES?|КОЛЕН(?:О|А|ЕЙ|И|НЫЙ|НОГО|НОМ|НЫХ|НОМУ|НЫЕ))\b')
_SIDE = r'(?:R|L|RIGHT|LEFT|RT|LT|ПРАВ(?:ОЕ|ЫЙ|ОГО)|ЛЕВ(?:ОЕ|ЫЙ|ОГО))'
_REGION_SIDE = re.compile(rf'\b({_SIDE})\s+{_KNEE.pattern}|{_KNEE.pattern}\s+({_SIDE})\b')


def region(groups):
    knee, sides = False, set()
    for _, items in groups.values():
        for ds in items:
            for tag in ('ImageLaterality', 'Laterality'):
                s = str(getattr(ds, tag, '')).upper().strip()
                if s in ('R', 'L', 'B'):
                    sides.add(s)
        for tag in ('BodyPartExamined', 'StudyDescription', 'ProtocolName', 'SeriesDescription'):
            value = re.sub(r'[_./-]', ' ', str(getattr(items[0], tag, '')).upper())
            if re.search(r'\b(?:BOTH|BILATERAL|BILAT|BIL|KNEES|R\s+L|L\s+R|ОБА|ОБОИХ|ОБЕИХ|КОЛЕНЕЙ|ДВУСТОРОНН\w*)\b', value):
                sides.add('B')
            if _KNEE.search(value):
                knee = True
                for m in _REGION_SIDE.finditer(value):
                    token = m[1] or m[2]
                    sides.add('R' if token.startswith(('R', 'П')) else 'L')
    return knee, sides


def stack(k, meta, items, pixels, side):
    a = items[0]
    if (not meta['geometry'] or len(items) < 3 or min(pixels.shape[1:]) < 32 or
            a.PhotometricInterpretation != 'MONOCHROME2'):
        return
    desc = re.sub(r'[_./-]', ' ', str(getattr(a, 'SeriesDescription', '')).upper())
    if re.search(r'\b(SCOUT|LOCALIZER|LOC|SURVEY|POST|GAD|C\+|DIXON|ADC|DWI)\b', desc):
        return
    if any(getattr(ds, 'ContrastBolusAgent', '') for ds in items):
        return
    fs = bool(re.search(r'\b(FS|FAT\s*SAT|FATSUPP|SPAIR|SPIR|STIR)\b', desc)
              or 'FS' in re.findall('[A-Z]+', str(getattr(a, 'ScanOptions', '')).upper()))
    if meta['name'] == 'T1' and not fs:
        kind = 't1'
    elif fs and meta['name'].split()[0] in ('T2', 'PD', 'STIR'):
        kind = 'fs'
    else:
        return
    x, y = np.asarray(a.ImageOrientationPatient, float).reshape(2, 3)
    normal = np.cross(x, y)
    if np.max(abs(normal)) < .9:
        return
    plane = ('sag', 'cor', 'ax')[np.argmax(abs(normal))]
    affine = np.eye(4)
    affine[:3, 0] = x * meta['spacing'][1]
    affine[:3, 1] = y * meta['spacing'][0]
    affine[:3, 3] = a.ImagePositionPatient
    affine[:3, 2] = (np.array(items[-1].ImagePositionPatient, float) - affine[:3, 3]) / (len(items)-1)
    if not np.isfinite(affine).all():
        return
    return dict(series=int(k), plane=plane, kind=kind, affine=affine, pixels=pixels, side=side)


def select(groups, arrays, mode='auto', side=None):
    """Return no raw DICOM strings. Each frame of reference is processed alone."""
    if mode == 'off':
        return None
    knee, sides = region(groups)
    if not knee and mode == 'auto':
        return None
    if side:
        sides.add(side)
    result = dict(status='unsupported', candidates=[], series=[], paired_planes=[], side='')
    if 'B' in sides or len(sides) > 1:
        result['limitation'] = 'laterality_conflict'
        return result
    result['side'] = next(iter(sides), '')
    families = defaultdict(list)
    for k, (meta, items) in groups.items():
        s = stack(k, meta, items, arrays[k], result['side'])
        if s is None:
            continue
        refs = {str(getattr(ds, 'FrameOfReferenceUID', '') or '') for ds in items}
        # Never pair data across unknown, mixed or different reference spaces.
        ref = next(iter(refs)) if len(refs) == 1 and '' not in refs else ('single', k)
        families[ref].append(s)
    if not any(s['kind'] == 'fs' for stacks in families.values() for s in stacks):
        result['limitation'] = 'no_supported_fs'
        return result
    try:
        from candidates import detect
    except ImportError:
        result.update(status='unavailable', limitation='scipy')
        return result
    for stacks in families.values():
        if not any(s['kind'] == 'fs' for s in stacks):
            continue
        result['series'].extend(s['series'] for s in stacks)
        result['candidates'].extend(detect(stacks))
    ids = {s['series']: s['plane'] for stacks in families.values() for s in stacks}
    result['paired_planes'] = sorted({ids[p['series']] for p in result['candidates'] if 'paired_series' in p})
    result['status'] = 'ok' if result['candidates'] else 'no_candidates'
    return result
