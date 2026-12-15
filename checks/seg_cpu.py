"""Synthetic-only smoke, inside the networkless sandbox from seg_cpu.sh."""
import json,os,sys,socket
from importlib.metadata import distributions
from pathlib import Path
assert {n for _,n in socket.if_nameindex()}=={'lo'}
assert sys.flags.isolated and __debug__
pins={entry.split("==")[0]:entry.split("==")[1].split()[0] for entry in Path("/lock").read_text().splitlines()}
import re
installed=list(distributions())
actual={re.sub(r"[-_.]+","-",d.metadata["Name"]).lower():d.version for d in installed}
assert len(installed)==len(pins)==114 and actual==pins
cfg=Path(os.environ['TOTALSEG_HOME_DIR'])
cfg.mkdir(exist_ok=True)
(cfg/'weights').mkdir(exist_ok=True)
(cfg/'config.json').write_text(json.dumps(dict(send_usage_stats=False,prediction_counter=0,totalseg_id="offline-synthetic")))
import torch,numpy as np,nibabel as nib,SimpleITK as sitk
import torchvision
assert torchvision.extension._has_ops() and torchvision.ops.nms(torch.zeros((1,4)),torch.ones(1),0.5).tolist()==[0]
from totalsegmentator.config import setup_totalseg
assert setup_totalseg()['send_usage_stats'] is False
from totalsegmentator.python_api import totalsegmentator
from totalsegmentator.map_to_binary import class_map
from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
assert torch.version.cuda is None and not torch.cuda.is_available()
assert callable(totalsegmentator) and callable(nnUNetPredictor)
labels={k:v for k,v in class_map['total'].items() if v in ('kidney_left','kidney_right','spleen')}
assert labels=={1:'spleen',2:'kidney_right',3:'kidney_left'}
predictor=nnUNetPredictor(device=torch.device("cpu"),perform_everything_on_device=False)
assert predictor.device.type=='cpu'
a=np.arange(120,dtype=np.int16).reshape(4,5,6)
b=torch.from_numpy(a).to(dtype=torch.float32)
assert torch.sum(b).item()==7140
assert np.array_equal(a,sitk.GetArrayFromImage(sitk.GetImageFromArray(a)))
n=nib.Nifti1Image(a.transpose(2,1,0),np.diag([.7,.9,2.,1.]))
assert np.array_equal(nib.Nifti1Image.from_bytes(n.to_bytes()).get_fdata().transpose(2,1,0),a)
assert json.loads((cfg/'config.json').read_text())['send_usage_stats'] is False
assert not list((cfg/'weights').iterdir())
print('PASS | 114 pinned distributions, CPU predictor, local API, label map, synthetic arrays. No inference.')
