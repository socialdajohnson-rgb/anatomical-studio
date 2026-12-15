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
    from totalsegmentator.python_api import totalsegmentator
    assert torch.version.cuda is None
    files = sorted(Path("/weights").rglob("*.pth"))
    assert len(files) == 6
    for f in files:
        assert set(torch.serialization.get_unsafe_globals_in_checkpoint(f)) == {"numpy.dtype", "numpy.core.multiarray.scalar"}
    allowed = [np.dtype, (np._core.multiarray.scalar, "numpy.core.multiarray.scalar"), np.dtypes.Float64DType, np.dtypes.Float32DType]
    x, y, z = np.ogrid[-48:48, -40:40, -32:32]
    data = np.where((x/40)**2 + (y/31)**2 < 1, 40, -1000) + z*0
    img = nib.Nifti1Image(data.astype(np.int16), np.diag([3.,3.,3.,1.]))
    with torch.serialization.safe_globals(allowed):
        from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
        organs, = [f for f in files if f.parts[2].startswith("Dataset291_")]
        predictor = nnUNetPredictor(device=torch.device("cpu"), perform_everything_on_device=False)
        predictor.initialize_from_trained_model_folder(str(organs.parents[1]), use_folds=(0,))
        assert len(predictor.list_of_parameters) == 1
        del predictor
        print("PASS organ predictor initialization", flush=True)
        out = totalsegmentator(img, output=None, task="total", ml=True, device="cpu",
                               nr_thr_resamp=1, nr_thr_saving=1, quiet=True,
                               roi_subset=["kidney_left", "kidney_right", "spleen"])
    assert out.shape == img.shape and np.allclose(out.affine, img.affine)
    labels = np.unique(out.get_fdata())
    assert labels.tolist() == [0.0], "Unexpected foreground on empty control"
    print("Main process peak RSS KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    assert json.loads(cfg.read_text())["send_usage_stats"] is False
    print("PASS synthetic grid", out.shape, "labels", labels.tolist())

if __name__ == "__main__":
    main()
