"""Synthetic native Slicer export. Run only through native_transfer.sh."""
from pathlib import Path
import socket, traceback
import slicer, vtk

def export():
    assert __debug__ and {n for _,n in socket.if_nameindex()}=={'lo'}
    assert slicer.app.applicationVersion=='5.12.4'
    assert Path(slicer.app.userSettings().fileName()).resolve().is_relative_to('/tmp')
    node=slicer.util.loadSegmentation('/input/Native.seg.nrrd')
    seg=node.GetSegmentation()
    assert seg.GetNumberOfSegments()==3
    seg.SetConversionParameter('Smoothing factor','0')
    seg.SetConversionParameter('Decimation factor','0')
    node.RemoveClosedSurfaceRepresentation()
    assert node.CreateClosedSurfaceRepresentation()
    for name in ('Step','Wing','Tower'):
        sid='Calibration_'+name
        assert seg.GetSegment(sid).GetName()==name
        ids=vtk.vtkStringArray()
        ids.InsertNextValue(sid)
        dest=Path('/out')/name
        dest.mkdir()
        # lps=False preserves RAS millimetres. Export one label per file.
        ok=slicer.modules.segmentations.logic().ExportSegmentsClosedSurfaceRepresentationToFiles(
            str(dest),node,ids,'STL',False,1.0,False)
        assert ok
        file,=dest.glob('*.stl')
        file.rename(dest.with_suffix('.stl'))
    print('AS555 EXPORT PASS',flush=True)

try:
    export()
except BaseException:
    traceback.print_exc()
    slicer.util.exit(1)
else:
    slicer.util.exit(0)
