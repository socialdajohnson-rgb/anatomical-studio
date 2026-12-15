"""Unscored public A1 only, inside the networkless CPU sandbox."""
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
    from totalsegmentator.python_api import totalsegmentator
    assert torch.version.cuda is None
    files = sorted(Path("/weights").rglob("*.pth"))
    assert len(files) == 6
    for f in files:
        assert set(torch.serialization.get_unsafe_globals_in_checkpoint(f)) == {"numpy.dtype", "numpy.core.multiarray.scalar"}
    allowed = [np.dtype, (np._core.multiarray.scalar, "numpy.core.multiarray.scalar"), np.dtypes.Float64DType, np.dtypes.Float32DType]
    torch.set_num_threads(2)
    with np.load('/source.npz',allow_pickle=False) as z:
        img = nib.Nifti1Image(z['data'], z['affine'])
    assert img.shape == (512,512,251)
    with torch.serialization.safe_globals(allowed):
        out = totalsegmentator(img, output=None, task="total", ml=True, device="cpu",
                               nr_thr_resamp=1, nr_thr_saving=1, quiet=True, roi_subset=["spleen"])
    assert out.shape == img.shape and np.allclose(out.affine, img.affine, atol=1e-5, rtol=0)
    values = np.asanyarray(out.dataobj)
    assert np.isin(values,[0,1]).all() and values.any() and not values.all()
    assert json.loads(cfg.read_text())['send_usage_stats'] is False
    with open('/out/mask.npz','xb') as f:
        np.savez_compressed(f, mask=values.astype('uint8').transpose(2,1,0), affine=out.affine)
    print("PASS isolated prediction, peak main RSS KiB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

if __name__ == '__main__':
    main()
