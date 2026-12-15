"""Independent synthetic landmarks for AS-629. Self-check uses pre-separated solids only."""
from pathlib import Path
import itertools
import json
import socket
import sys

assert __debug__ and {n for _,n in socket.if_nameindex()}=={'lo'}
out=Path('/out')
# Inclusive IJK boxes, with a deliberate 2x2x2 overlap across label identities.
boxes={'Step_1':(4,13,3,11,2,8),'Step_2':(31,44,14,22,7,15),'Wing_1':(12,16,10,18,7,14)}

def expected(name):
    x,X,y,Y,z,Z=boxes[name]
    grid=range(x,X+1),range(y,Y+1),range(z,Z+1)
    points=set()
    for i,j,k in itertools.product(*grid):
        for axis,r in enumerate(grid):
            for sign in (-1,1):
                p=[i,j,k]
                if p[axis]+sign not in r:
                    p[axis]+=sign*.5
                    a,b,c=p
                    points.add((1.25*b-23,16-.75*a,31-2*c))
    return points

def check(name,vertices):
    target=expected(name)
    assert len(vertices)==len(target) and {tuple(round(float(x),4) for x in p) for p in vertices}==target,name

def fixture(adapter):
    import numpy as np
    sys.path.insert(0,'/code')
    from label_surface import surface,export
    ras=np.array([[0,1.25,0,-23],[-.75,0,0,16],[0,0,-2,31],[0,0,0,1]])
    lps=np.array([[0,-1.25,0,23],[.75,0,0,-16],[0,0,-2,31],[0,0,0,1]])
    solids={}
    for name,(x,X,y,Y,z,Z) in boxes.items():
        mask=np.zeros((30,44,50),bool)
        mask[z:Z+1,y:Y+1,x:X+1]=True
        solids[name]=mask
    parts={'Step':((solids['Step_1']|solids['Step_2']).astype('uint8'),ras.copy()),
           'Wing':(solids['Wing_1'].copy(),ras.copy())}
    assert np.count_nonzero(parts['Step'][0]&parts['Wing'][0])==8
    if adapter:
        from mask_adapter import build
        snapshot={k:(m.copy(),a.copy()) for k,(m,a) in parts.items()}
        result=build(parts,surface)
        for k,(m,a) in snapshot.items():
            assert np.array_equal(parts[k][0],m) and np.array_equal(parts[k][1],a)
        assert set(result)==set(snapshot)
        meshes={f'{key}_{i}':pair for key,pairs in result.items() for i,pair in enumerate(pairs,1)}
        for fault in ('offset','boundary','empty'):
            m,a=snapshot['Wing']
            m,a=m.copy(),a.copy()
            if fault=='offset':
                a[0,3]+=.5
            elif fault=='boundary':
                m[0,10,12]=True
            else:
                m.fill(False)
            try:
                build(dict(snapshot,Wing=(m,a)),surface)
            except ValueError:
                continue
            raise AssertionError(fault)
    else:
        # No cropping, coordinate conversion or component labelling logic from the candidate.
        meshes={k:surface(m,lps) for k,m in solids.items()}
    assert set(meshes)==set(boxes)
    for name,(v,f) in meshes.items():
        check(name,v)
        export(out/(name+'.obj'),v,f)
    v=meshes['Step_1'][0]
    for bad in (v*[-1,-1,1],v+[0,0,2],meshes['Step_2'][0],v[:-1]):
        try:
            check('Step_1',bad)
        except AssertionError:
            continue
        raise AssertionError('invalid landmark set passed')

def scene(job):
    import bpy,bmesh
    if job=='build':
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.unit_settings.system='METRIC'
        for name in boxes:
            assert bpy.ops.wm.obj_import(filepath=str(out/(name+'.obj')),global_scale=.001,
                forward_axis='Y',up_axis='Z',validate_meshes=False)=={'FINISHED'}
        bpy.context.view_layer.update()
    objects=bpy.context.scene.objects
    assert set(objects.keys())==set(boxes)
    report={}
    for name in boxes:
        obj=objects[name]
        assert obj.type=='MESH' and obj.visible_get() and not obj.hide_select
        obj.hide_set(True)
        assert not obj.visible_get() and all(o.visible_get() for o in objects if o!=obj)
        obj.hide_set(False)
        check(name,[tuple(1000*x for x in obj.matrix_world@v.co) for v in obj.data.vertices])
        bm=bmesh.new()
        bm.from_mesh(obj.data)
        assert all(e.is_contiguous and e.is_manifold for e in bm.edges)
        assert bm.calc_volume(signed=True)*obj.matrix_world.determinant()>0
        report[name]=dict(vertices=len(bm.verts),faces=len(bm.faces))
        bm.free()
    if job=='build':
        assert bpy.ops.wm.save_as_mainfile(filepath='/out/Calibration.blend',check_existing=False)=={'FINISHED'}
    folder=out if job=='build' else Path('/verification')
    (folder/(job+'.json')).write_text(json.dumps(report,sort_keys=True)+'\n')

job=sys.argv[-1]
if job in ('build','reopen'):
    scene(job)
else:
    assert job in ('reference','adapter')
    fixture(job=='adapter')
