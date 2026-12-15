"""CPU-only synthetic execution check. Never read a scan or accept a user path."""
import json
import os
from pathlib import Path
import resource
import socket
import sys

def main():
    assert sys.flags.isolated and __debug__
    assert {n for _, n in socket.if_nameindex()} == {"lo"}
    assert os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] == "1"
    cfg = Path("/tmp/seg/config.json")
    cfg.parent.mkdir()
    cfg.write_text(json.dumps(dict(send_usage_stats=False, prediction_counter=0, totalseg_id="offline-synthetic")))
    import torch
    import numpy as np
    import nibabel as nib
    assert torch.version.cuda is None
    files = sorted(Path("/weights").rglob("*.pth"))
    assert len(files) == 6
    for f in files:
        assert set(torch.serialization.get_unsafe_globals_in_checkpoint(f)) == {"numpy.dtype", "numpy.core.multiarray.scalar"}
    allowed = [np.dtype, (np._core.multiarray.scalar, "numpy.core.multiarray.scalar"), np.dtypes.Float64DType, np.dtypes.Float32DType]
    import time
    from unittest.mock import patch
    from totalsegmentator.config import setup_nnunet
    setup_nnunet()
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
    from totalsegmentator import nnunet as engine
    torch.set_num_threads(2)
    shape = (73, 65, 49)
    box = np.s_[5:65, 9:57, 7:43]
    affine = np.array([[0, -1.5, 0, 63], [1, 0, 0, -37],
                       [0, 0, 3, 17], [0, 0, 0, 1]], dtype=float)
    x,y,z = np.indices(shape)
    data = np.where(((x-35)/27)**2 + ((y-32)/21)**2 < 1, 30 + z, -1000)
    data[14:19,20:25,26:31] = 460
    mask = np.zeros(shape, dtype=np.uint8)
    mask[box] = 1
    crop = nib.Nifti1Image(mask, affine)
    def predict():
        img = nib.Nifti1Image(data.astype(np.int16), affine)
        result, _, _ = engine.nnUNet_predict_image(
            img, None, [291], model='3d_fullres', folds=[0],
            trainer='nnUNetTrainerNoMirroring', resample=1.5,
            crop=crop, crop_addon=[0,0,0], device='cpu', quiet=True,
            nr_threads_saving=1, nr_threads_resampling=1,
            roi_subset=['spleen','kidney_right','kidney_left'])
        assert result.shape == shape and np.array_equal(result.affine, affine)
        labels = result.get_fdata()
        assert set(np.unique(labels)) <= {0,1,2,3} and not labels[mask==0].any()
        return labels

    # Independently derive model indices from the known crop and orientation.
    # Model X follows reversed input Y, model Y follows X, Z is unchanged.
    def nearest(n, m):
        return (2*np.arange(n)*(m-1)+n-1)//(2*(n-1))
    def restore(raw):
        assert raw.shape == (48,40,72)
        ref = np.zeros(shape,dtype=np.uint8)
        ref[box] = raw[np.ix_(np.arange(47,-1,-1),nearest(60,40),nearest(36,72))].transpose(1,0,2)
        return ref

    def read_grid(folder):
        grid = nib.load(Path(folder)/'s01_0000.nii.gz')
        assert grid.shape == (48,40,72)
        assert np.allclose(grid.affine, [[1.5,0,0,-21],[0,1.5,0,-32],
                                         [0,0,1.5,38],[0,0,0,1]],rtol=0,atol=1e-5)
        # The bright block is off center on every axis. Its center (16,22,28)
        # maps to (34,7.27,42.6) in the resampled canonical image.
        values = grid.get_fdata()
        assert values[34,7,43] == 460 and values[34,7,15] != 460
        assert np.allclose(np.argwhere(values >= 450).mean(axis=0),
                           [34,11*39/59,21*71/35], rtol=0, atol=0.55)
        return grid

    # Separate geometric positive control. These markers are NOT predictions.
    marker = np.zeros((48,40,72),dtype=np.uint8)
    marker[2:8,12:21,50:57] = 1
    marker[19:26,28:33,7:12] = 2
    marker[39:48,0:4,22:29] = 3
    def inject(src,dst,task,*args,**kwargs):
        assert task == 291
        grid = read_grid(src)
        nib.save(nib.Nifti1Image(marker,grid.affine),Path(dst)/'s01.nii.gz')
    with patch.object(engine,'nnUNetv2_predict',inject):
        control = predict()
    ref = restore(marker)
    assert np.array_equal(control,ref) and set(np.unique(control))=={0,1,2,3}
    assert all(not np.array_equal(control,np.roll(ref,1,axis)) for axis in range(3))
    print('PASS independent marker grid',ref.size,np.bincount(ref.ravel()).tolist(),flush=True)

    original = engine.nnUNetv2_predict
    sliding = nnUNetPredictor.predict_sliding_window_return_logits
    outputs, forwards = [], []
    def observe(self, image):
        logits = sliding(self,image)
        assert logits.ndim==4 and logits.shape[0]>3 and torch.isfinite(logits).all()
        assert float(logits.max()-logits.min())>0
        forwards.append(tuple(logits.shape))
        assert logits.device.type == 'cpu'
        return logits
    def capture(src,dst,task,*args,**kwargs):
        assert task==291 and args[0]=='3d_fullres'
        grid=read_grid(src)
        result=original(src,dst,task,*args,**kwargs)
        pred=nib.load(Path(dst)/'s01.nii.gz')
        assert np.allclose(pred.affine,grid.affine,atol=1e-5,rtol=0)
        raw=pred.get_fdata()
        assert np.isfinite(raw).all() and np.array_equal(raw,raw.astype(np.uint8))
        outputs.append(np.where(np.isin(raw,[1,2,3]),raw,0))
        return result
    start=time.monotonic()
    with torch.serialization.safe_globals(allowed), patch.object(engine,'nnUNetv2_predict',capture), \
            patch.object(nnUNetPredictor,'predict_sliding_window_return_logits',observe):
        labels=predict()
    assert forwards and len(outputs)==1 and np.array_equal(labels,restore(outputs[0]))
    print("PASS finite nonconstant CPU logits",forwards)
    assert json.loads(cfg.read_text())['send_usage_stats'] is False
    print('PASS Dataset291 full resolution and restored grid',shape,'counts',np.bincount(labels.astype(int).ravel(),minlength=4).tolist())
    print('Seconds',round(time.monotonic()-start,2),'main peak RSS KiB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

if __name__=='__main__':
    main()
