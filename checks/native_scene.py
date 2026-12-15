"""Independent calibration oracle inside Blender, with no segmentation library."""
from pathlib import Path
import bpy,bmesh,struct,math
import hashlib,itertools,json,socket,sys

root=Path('/out')
job=sys.argv[-1]
assert __debug__ and job in ('build','reopen') and {n for _,n in socket.if_nameindex()}=={'lo'}
# Inclusive XYZ bounds independently specified for each pair of joined blocks.
boxes={'Step':[(4,13,3,11,2,8),(14,19,7,11,6,8)],
       'Wing':[(9,15,25,37,12,22),(11,15,20,24,16,20)],
       'Tower':[(31,44,14,22,7,15),(34,37,17,21,16,19)]}

def expected(name):
    inside=set()
    for x,X,y,Y,z,Z in boxes[name]:
        inside.update(itertools.product(range(x,X+1),range(y,Y+1),range(z,Z+1)))
    surface=set()
    for p in inside:
        for axis,step in itertools.product(range(3),[-1,1]):
            q=list(p)
            q[axis]+=step
            if tuple(q) in inside:
                continue
            q[axis]-=step/2
            x,y,z=q
            surface.add((1.25*y-23,16-.75*x,31-2*z))
    return surface

def validate(name,points):
    target=expected(name)
    actual={tuple(round(v,3) for v in row) for row in points}
    if len(points)!=len(target) or actual!=target:
        raise ValueError('landmarks')
    limits=lambda rows:[f(axis) for axis in zip(*rows) for f in (min,max)]
    errors=[abs(x-y) for x,y in zip(limits(points),limits(target))]
    if max(errors)>.001:
        raise ValueError('bounds')
    return dict(vertices=len(points),bounds_mm=limits(target),worst_bound_error_mm=max(errors))

def oriented(points,faces):
    def key(face):
        xyz=[tuple(round(c,3) for c in points[j]) for j in face]
        return min(tuple(xyz[i:]+xyz[:i]) for i in range(3))
    return sorted(key(face) for face in faces)

def read_stl(name):
    data=(root/(name+'.stl')).read_bytes()
    assert data.startswith(b'3D Slicer output. SPACE=RAS')
    count,=struct.unpack_from('<I',data,80)
    assert 0<count<5000 and len(data)==84+50*count
    xyz=[]
    triangles=[]
    for row in struct.iter_unpack('<12fH',data[84:]):
        assert row[-1]==0
        triangles.append(list(range(len(xyz),len(xyz)+3)))
        xyz.extend([row[3:6],row[6:9],row[9:12]])
    assert {tuple(round(x,9) for x in row) for row in xyz}==expected(name),name
    def six_volume(face):
        (x,y,z),(a,b,c),(u,v,w)=(xyz[i] for i in face)
        return x*(b*w-c*v)+y*(c*u-a*w)+z*(a*v-b*u)
    signed=math.fsum(map(six_volume,triangles))/6
    # Pinned synthetic fixture only. One genus-zero solid per label, no cavities.
    expected_volume=json.loads((root/'reference.json').read_text())[name]
    assert math.isclose(abs(signed),expected_volume,abs_tol=1e-8)
    return xyz,triangles,hashlib.sha256(data).hexdigest(),signed

scene=bpy.context.scene
if job=='build':
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.unit_settings.system='METRIC'
    scene.unit_settings.scale_length=1
    for name,color in zip(boxes,[(.11,.68,.58,1),(.99,.49,.19,1),(.36,.42,.94,1)]):
        path=root/(name+'.stl')
        xyz,triangles,_,signed=read_stl(name)
        assert bpy.ops.wm.stl_import(filepath=str(path),forward_axis='Y',up_axis='Z',
            global_scale=.001,use_mesh_validate=False)=={'FINISHED'}
        obj=scene.objects[name]
        before=[tuple(1000*c for c in obj.matrix_world@v.co) for v in obj.data.vertices]
        assert oriented(before,[list(p.vertices) for p in obj.data.polygons])==oriented(xyz,triangles)
        if signed<0:
            obj.data.flip_normals()
            obj.data.update()
        mat=bpy.data.materials.new(name+' Display')
        mat.diffuse_color=color
        mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=color
        obj.data.materials.append(mat)
        obj.select_set(False)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                space=area.spaces.active
                space.region_3d.view_distance=.15
                space.region_3d.view_location=(0,0,.005)
                space.overlay.show_overlays=False
                space.shading.color_type='MATERIAL'
    bpy.context.view_layer.update()
assert sorted(o.name for o in scene.objects)==sorted(boxes)
assert scene.unit_settings.system=='METRIC' and scene.unit_settings.scale_length==1
observed={}
for name in boxes:
    obj=scene.objects[name]
    assert obj.visible_get() and not obj.hide_select and obj.type=='MESH'
    obj.select_set(True)
    assert obj.select_get()
    obj.select_set(False)
    obj.hide_set(True)
    assert not obj.visible_get()
    obj.hide_set(False)
    bm=bmesh.new()
    bm.from_mesh(obj.data)
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert all(v.is_manifold for v in bm.verts)
    assert all(len(f.verts)==3 for f in bm.faces)
    seen=set()
    stack=[next(iter(bm.verts))]
    while stack:
        vertex=stack.pop()
        if vertex in seen:
            continue
        seen.add(vertex)
        stack.extend(edge.other_vert(vertex) for edge in vertex.link_edges)
    assert len(seen)==len(bm.verts)
    cubic_mm=bm.calc_volume(signed=True)*obj.matrix_world.determinant()*1e9
    assert cubic_mm>0 and obj.matrix_world.determinant()>0
    assert len(bm.faces)==2*len(bm.verts)-4
    bm.free()
    coords=[tuple(1000*c for c in obj.matrix_world@v.co) for v in obj.data.vertices]
    observed[name]=validate(name,coords)
    xyz,triangles,observed[name]['sha256'],signed=read_stl(name)
    assert math.isclose(cubic_mm,abs(signed),rel_tol=1e-6),(name,cubic_mm,signed)
    observed[name].update(native_signed_mm3=signed,flipped=signed<0,blender_mm3=cubic_mm)
    if signed<0:
        triangles=[face[::-1] for face in triangles]
    expected_faces=oriented(xyz,triangles)
    assert oriented(coords,[list(p.vertices) for p in obj.data.polygons])==expected_faces
    assert oriented(xyz,[triangles[0][::-1],*triangles[1:]])!=expected_faces
    observed[name]['triangles']=len(triangles)
    for bad in [[(-x,y,z) for x,y,z in coords],[(x,y,z+2) for x,y,z in coords],
                [(x/1000,y/1000,z/1000) for x,y,z in coords],coords[:-1],
                [(coords[0][0]+.1,*coords[0][1:]),*coords[1:]]]:
        try:
            validate(name,bad)
        except ValueError:
            continue
        raise AssertionError('mutation accepted')
if job=='build':
    assert bpy.ops.wm.save_as_mainfile(filepath='/out/Calibration.blend',check_existing=False)=={'FINISHED'}
observed['blender']=bpy.app.version_string
report_dir=root if job=='build' else Path('/verification')
(report_dir/(job+'.json')).write_text(json.dumps(observed,sort_keys=True,indent=2)+'\n')
