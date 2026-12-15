"""Run only in Slicer via the networkless synthetic test. No user paths."""
import hashlib
import json
from pathlib import Path
import socket
import traceback
import numpy as np
import vtk
import slicer

def verify(path,expected,ref):
    node=slicer.util.loadSegmentation(str(path))
    seg=node.GetSegmentation()
    assert seg.GetNumberOfSegments()==3
    for name,array in expected.items():
        sid='Calibration_'+name
        assert seg.GetSegment(sid).GetName()==name
        actual=slicer.util.arrayFromSegmentBinaryLabelmap(node,sid,ref)
        assert np.array_equal(actual,array),name
    return node

def run():
    assert __debug__ and {n for _,n in socket.if_nameindex()}=={'lo'}
    assert slicer.app.applicationVersion=='5.12.4'
    settings=Path(slicer.app.userSettings().fileName()).resolve()
    assert settings.is_relative_to('/tmp'), 'settings location'
    assert not getattr(slicer,'dicomDatabase',None) or not slicer.dicomDatabase.isOpen
    ref=slicer.mrmlScene.AddNewNodeByClass('vtkMRMLScalarVolumeNode','Synthetic grid')
    slicer.util.updateVolumeFromArray(ref,np.zeros((30,44,50),dtype=np.uint8))
    transform=vtk.vtkMatrix4x4()
    transform.DeepCopy([0,1.25,0,-23,-.75,0,0,16,0,0,-2,31,0,0,0,1])
    ref.SetIJKToRASMatrix(transform)
    labels=np.load('/input/labels.npy',allow_pickle=False)
    orig={n:labels==i for i,n in enumerate(('Step','Wing','Tower'),1)}
    edited={n:v.copy() for n,v in orig.items()}
    edited['Step'][6:9,7:12,19]=True
    shared={n:v.copy() for n,v in edited.items()}
    shared['Step'][12,25,9]=True
    cases={'Calibration':orig,'Edited':edited,'Overlap':shared}
    output=Path('/out/Native.seg.nrrd')
    two=output.with_name('NativeOverlap.seg.nrrd')
    if not output.exists():
        for key,expected in cases.items():
            node=verify(Path('/input')/(key+'.seg.nrrd'),expected,ref)
            if key=='Calibration':
                node.SetReferenceImageGeometryParameterFromVolumeNode(ref)
                slicer.util.updateSegmentBinaryLabelmapFromArray(edited['Step'].astype('uint8'),
                        node,'Calibration_Step',ref)
                assert slicer.util.saveNode(node,str(output))
            if key=='Overlap':
                assert slicer.util.saveNode(node,str(two))
            slicer.mrmlScene.RemoveNode(node)
        print('AS554 INPUT PASS',flush=True)
    else:
        verify(output,edited,ref)
        verify(two,shared,ref)
        report=dict(version=slicer.app.applicationVersion,revision=str(slicer.app.repositoryRevision),
                    edited_voxels=15,settings_isolated=True,network_isolated=True,
                    foreground={n:int(v.sum()) for n,v in edited.items()},
                    overlap_sha256=hashlib.sha256(two.read_bytes()).hexdigest(),
                    native_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
        (Path('/out')/'report.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
        print('AS554 REOPEN PASS',flush=True)

try:
    run()
except BaseException:
    traceback.print_exc()
    slicer.util.exit(1)
else:
    slicer.util.exit(0)
