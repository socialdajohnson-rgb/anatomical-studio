"""Three fresh offline processes. Synthetic fixture only."""
import hashlib,json,socket,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,'/code')
from synthetic_segments import write,reopen
from label_surface import surface,export

assert __debug__ and {n for _,n in socket.if_nameindex()}=={'lo'}
root=Path('/out')
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

source=json.loads(Path('/source.json').read_bytes())
assert digest(Path('/labels.npy'))==source['mask']
labels=np.load('/labels.npy',allow_pickle=False)
original={k:labels==v['label'] for k,v in source['parts'].items()}
affine=np.array(source['xyz_to_lps_mm'])
base=root/'Calibration.seg.nrrd'
edit=root/'Edited.seg.nrrd'
overlap=root/'Overlap.seg.nrrd'
mode=sys.argv[-1]
if mode=='write':
    write(base,original,affine)
elif mode=='edit':
    masks,grid=reopen(base,affine)
    assert all(np.array_equal(masks[k],v) for k,v in original.items())
    masks['Step'][6:9,7:12,19]=True
    write(edit,masks,grid)
    masks['Step'][12,25,9]=True
    write(overlap,masks,grid)
elif mode=='verify':
    report={'input':source['mask'],'files':{}}
    changed=labels.copy()
    changed[6:9,7:12,19]=1
    assert (changed!=labels).sum()==15
    for p in (base,edit,overlap):
        header,data=p.read_bytes().split(b'\n\n',1)
        lines=header.decode('ascii').splitlines()
        assert lines[0]=='NRRD0004'
        lines=[s for s in lines[1:] if not s.startswith('#')]
        assert len({s.split(':',1)[0] for s in lines})==len(lines)
        layers=2 if p==overlap else 1
        assert 'encoding: raw' in lines and 'type: unsigned char' in lines
        assert 'space: left-posterior-superior' in lines and 'space origin: (23,-16,31)' in lines
        assert 'dimension: '+str(4 if layers==2 else 3) in lines
        assert 'sizes: '+('2 ' if layers==2 else '')+'50 44 30' in lines
        assert 'kinds: '+('list ' if layers==2 else '')+'domain domain domain' in lines
        assert 'space directions: '+('none ' if layers==2 else '')+'(0,0.75,0) (-1.25,0,0) (0,0,-2)' in lines
        assert 'Segmentation_ReferenceImageExtentOffset:=0 0 0' in lines
        target=labels if p==base else changed
        masks,grid=reopen(p,affine)
        wanted={'Step':target==1,'Wing':target==2,'Tower':target==3}
        if p==overlap:
            wanted['Step'][12,25,9]=True
            assert wanted['Wing'][12,25,9]
            raw=np.zeros((30,44,50,2),dtype='u1')
            raw[...,0][wanted['Step']]=1
            raw[...,0][wanted['Tower']]=3
            raw[...,1][wanted['Wing']]=2
        else:
            raw=target
        assert data==raw.tobytes()
        step_box={base:'4 18 3 11 2 8',edit:'4 19 3 11 2 8',overlap:'4 19 3 25 2 12'}[p]
        row=dict(sha256=digest(p),layers=layers,parts={})
        for i,(name,box) in enumerate(zip(['Step','Wing','Tower'],[step_box,'9 15 20 37 12 22','31 44 14 22 7 19'])):
            assert f'Segment{i}_Extent:={box}' in lines
            assert f'Segment{i}_Layer:={int(i==1 and p==overlap)}' in lines
            assert f'Segment{i}_LabelValue:={i+1}' in lines
            assert np.array_equal(masks[name],wanted[name])
            item=dict(voxels=int(masks[name].sum()),extent=box)
            if p!=overlap:
                mesh=root/(p.stem+'-'+name+'.obj')
                vertices,faces=surface(masks[name],grid)
                export(mesh,vertices,faces)
                item['obj']=digest(mesh)
                same=item['obj']==source['parts'][name]['obj']
                assert same==(p==base or name!='Step')
                if name=='Step':
                    assert vertices[:,1].min()==16-.75*(18.5 if p==base else 19.5)
            row['parts'][name]=item
        report['files'][p.name]=row
    original_bytes=base.read_bytes()
    for before,after in [(b'origin: (23',b'origin: (22'),(b'0_Layer:=0',b'0_Layer:=1'),
                         (b'0_Extent:=4',b'0_Extent:=3'),(b'0_LabelValue:=1',b'0_LabelValue:=2'),
                         (b'0_Name:=Step',b'0_Name:=Wing')]:
        assert original_bytes.count(before)==1
        bad=root/'mutant.seg.nrrd'
        bad.write_bytes(original_bytes.replace(before,after))
        try:
            reopen(bad,affine)
        except ValueError:
            bad.unlink()
        else:
            raise AssertionError(before)
    assert digest(base)==report['files'][base.name]['sha256']
    (root/'verified.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('PASS | Three reopened volumes, overlap preserved, 15 edits isolated, six mesh checks')
else:
    raise ValueError('mode')
