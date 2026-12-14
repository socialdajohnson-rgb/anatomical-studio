"""Reopen three disposable fault cases without modifying accepted artifacts."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from run import BLENDER, LIMITS, run
root=Path(__file__).resolve().parents[1]
scene=root/'runs/AS-002/integrated'
def check():
    rejected={}
    with tempfile.TemporaryDirectory(dir=root/'runs') as tmp:
        for fault in ('mirror','units','missing'):
            out=Path(tmp)/fault
            shutil.copytree(scene,out)
            if fault=='missing':
                (out/'measured.json').unlink()
                expected='Missing or linked measured.json'
            else:
                script="""import bpy,sys
for obj in bpy.context.scene.objects:
    for v in obj.data.vertices:
        if sys.argv[-2]=='mirror': v.co.x*=-1
        else: v.co *= 1000
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1],check_existing=False)
"""
                expected='Blender Left missing or duplicate corners'
                subprocess.run([BLENDER,'-b','--factory-startup','--disable-autoexec','--offline-mode','-t','1',str(scene/'phantom.blend'),'--python-exit-code','1','--python-expr',script,'--',fault,str(out/'phantom.blend')],capture_output=True,timeout=30,check=True)
            try:run(out)
            except ValueError as exc:
                if str(exc)!=expected: raise
                rejected[fault]=str(exc)
            else:raise RuntimeError('Accepted '+fault)
    print(json.dumps({'rejected_disposable_copies':rejected},indent=2))
if __name__=='__main__':check()
