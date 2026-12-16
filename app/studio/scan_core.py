"""Offline CT reader and shared coordinates. No acquisition or catalog imports."""
from pathlib import Path
import hashlib
import json
from io import BytesIO
import warnings
import numpy as np
import pydicom
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, ImplicitVRLittleEndian
from pydicom.multival import MultiValue
from voxel_frame import make_affine


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


MAX_OBJECT=16*1024**2
SYNTAXES=(str(ImplicitVRLittleEndian),str(ExplicitVRLittleEndian))

STRINGS=('PatientID','PatientAge','SeriesInstanceUID','StudyInstanceUID','SOPInstanceUID',
         'FrameOfReferenceUID','Modality','PhotometricInterpretation','SOPClassUID')
INTEGERS=('Rows','Columns','BitsAllocated','BitsStored','HighBit','SamplesPerPixel',
          'PixelRepresentation','NumberOfFrames')
REALS=('SliceThickness','RescaleSlope','RescaleIntercept')
VECTORS=('ImagePositionPatient','ImageOrientationPatient','PixelSpacing')
TAGS=STRINGS+INTEGERS+REALS+VECTORS+('ImageType',)


def header(raw):
    require(0<len(raw)<=MAX_OBJECT, 'size')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')  # vendor formatting quirks; every value used is checked below
        data=pydicom.dcmread(BytesIO(raw),force=False,stop_before_pixels=True,
                             specific_tags=list(TAGS))
        meta=data.file_meta
        require(meta.TransferSyntaxUID in SYNTAXES, 'syntax')
        require(data.SOPClassUID==meta.MediaStorageSOPClassUID==CTImageStorage, 'ct_class')
        require(data.SOPInstanceUID==meta.MediaStorageSOPInstanceUID, 'file_identity')
        result={'TransferSyntaxUID':str(meta.TransferSyntaxUID)}
        for name in TAGS:
            if name not in data:
                continue
            value=data[name].value
            if name in STRINGS:
                require(value is None or isinstance(value,str),'string')
                result[name]='' if value is None else str(value)
            elif name in INTEGERS:
                require(isinstance(value,int) and not isinstance(value,bool),'integer')
                result[name]=int(value)
            elif name in REALS:
                # Empty optional thickness provides no measurement. Geometry still
                # requires the projected position of every slice to establish spacing.
                if name=='SliceThickness' and value is None:
                    continue
                require(value is not None, 'empty_transform')
                result[name]=float(value)
            elif name in VECTORS:
                require(isinstance(value,MultiValue),'vector')
                result[name]=[float(v) for v in value]
            else:
                parts=list(value) if isinstance(value,MultiValue) else [value]
                require(all(isinstance(v,str) and v.strip() for v in parts),'image_type')
                result[name]=[str(v) for v in parts]
        return result

ORIENT_TOL = 1e-4      # direction cosines may differ from an exact axis by float noise
INPLANE_TOL_MM = 0.5   # slices must share their in-plane origin within this (series_gate)


def geometry(headers):
    """Order an axis-aligned stack. Returns (order, axes, signs, spacing).

    Tolerances match series_gate: direction cosines within 1e-4 of an axis, slice origins within
    0.5 mm in plane, steps within 1 % or 0.05 mm of the median. Tilted or oblique stacks are refused.
    """
    require(len(headers)>=2,'stack')
    x,y=np.asarray(headers[0]['ImageOrientationPatient'],dtype=float).reshape(2,3)
    raw=np.array([x,y,np.cross(x,y)])
    basis=np.round(raw)
    require(np.isin(basis,(-1.,0.,1.)).all() and np.abs(raw-basis).max()<ORIENT_TOL and
            np.array_equal(basis@basis.T,np.eye(3)),'requires_oblique_review')
    require(all(np.abs(np.asarray(h['ImageOrientationPatient'],float)-basis[:2].ravel()).max()<ORIENT_TOL
                for h in headers),'inconsistent_axes')
    pos=np.array([h['ImagePositionPatient'] for h in headers],dtype=float)
    require(np.isfinite(pos).all() and pos.shape==(len(headers),3),'positions')
    projected=pos@basis.T
    order=np.argsort(projected[:,2])
    steps=np.diff(projected[order,2])
    step=float(np.median(steps))
    require(step>0 and np.max(abs(steps-step))<=max(0.05,0.01*step) and
            np.max(np.ptp(projected[:,:2],axis=0))<INPLANE_TOL_MM,'grid')
    dy,dx=headers[0]['PixelSpacing']
    require(all(np.allclose(h['PixelSpacing'],[dy,dx],rtol=0,atol=1e-6) for h in headers) and
            np.isfinite([dx,dy]).all() and min(dx,dy)>0,'spacing')
    # Rows of basis are the directions of storage x, y, z in LPS.
    xyz=np.argmax(abs(basis),axis=0)
    axes=tuple(int(2-i) for i in xyz[::-1])
    signs=tuple(int(basis[xyz[i],i]) for i in (2,1,0))
    spacing=tuple(float((dx,dy,step)[i]) for i in xyz[::-1])
    return order,axes,signs,spacing


def plane(raw,h):
    require(h['TransferSyntaxUID'] in SYNTAXES and len(raw)<=MAX_OBJECT,'syntax')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')  # vendor formatting quirks; every value used is checked below
        ds=pydicom.dcmread(BytesIO(raw),force=False,specific_tags=list(TAGS)+['PixelData'])
        require(ds.file_meta.TransferSyntaxUID==h['TransferSyntaxUID'] and
                ds.SOPInstanceUID==h['SOPInstanceUID'],'instance')
        require(len(ds.PixelData)==2*h['Rows']*h['Columns'],'pixel_length')
        native=ds.pixel_array
    require(native.shape==(h['Rows'],h['Columns']),'pixel_shape')
    # Check every sample against independent low-bit masking and sign extension.
    bits=h['BitsStored']
    reference=np.frombuffer(ds.PixelData,dtype='<u2').astype(np.int32)
    reference&=(1<<bits)-1
    if h['PixelRepresentation']:
        sign=1<<(bits-1)
        reference=(reference^sign)-sign
    require(np.array_equal(reference,native.ravel()),'sample_mismatch')
    with np.errstate(over='raise',invalid='raise'):
        values=native.astype(np.float64)*h['RescaleSlope']+h['RescaleIntercept']
        display=values.astype('<f4')
    require(np.isfinite(display).all() and np.allclose(values,display,rtol=1e-6,atol=1e-6),'range')
    return display

LABELS = ('kidney_left', 'kidney_right', 'spleen')
COLOURS = {'kidney_left': '0.80 0.42 0.32', 'kidney_right': '0.86 0.55 0.36', 'spleen': '0.55 0.24 0.38'}
FLIP = np.diag([-1.0, -1.0, 1.0, 1.0])  # LPS <-> RAS, its own inverse


def _sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


def _load(path):
    return json.loads(path.read_text())

def import_stack(run, raw, headers, manifest):
    """Same ordering, calibrated pixels and affine for every input route."""
    order, _, _, _ = geometry(headers)
    iop = np.asarray(headers[0]['ImageOrientationPatient'], float)
    normal = np.cross(iop[:3], iop[3:])
    along = np.array([np.dot(headers[i]['ImagePositionPatient'], normal) for i in order])
    step = float(np.median(np.diff(along)))
    first = headers[order[0]]
    lps = np.array(make_affine(first['ImageOrientationPatient'], first['ImagePositionPatient'],
                               first['PixelSpacing'], step))
    volume = np.stack([plane(raw[i], headers[i]) for i in order])  # Z, Y, X
    dest = run / '01-import'
    dest.mkdir()
    np.save(dest / 'scan.npy', volume)  # runs in the metadata env, which has no NIfTI writer
    info = dict(slices=len(raw), shape_zyx=list(volume.shape), xyz_to_lps=lps.tolist(),
                xyz_to_ras=(FLIP @ lps).tolist(), spacing_xyz=np.linalg.norm(lps[:3, :3], axis=0).tolist(),
                source_manifest_sha256=manifest)
    _save(dest / 'import.json', info)
    return dict(slices=len(raw), shape_zyx=info['shape_zyx'])

def _scan(run):
    import nibabel as nib
    info = _load(run / '01-import' / 'import.json')
    volume = np.load(run / '01-import' / 'scan.npy')
    if list(volume.shape) != info['shape_zyx']:
        raise ValueError('scan grid changed after import')
    return nib.Nifti1Image(volume.transpose(2, 1, 0), np.array(info['xyz_to_ras'])), info
