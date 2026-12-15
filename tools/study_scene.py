"""Build or inspect the AS-233 synthetic calibration in offline Blender."""
from pathlib import Path
import json
import sys
import bpy
import numpy as np
from mathutils import Vector

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
from geometry_compare import compare_geometry

mode, target = sys.argv[sys.argv.index('--')+1:]
out = Path(target).resolve()
scene = bpy.context.scene
names = ('Orbit','Helix','Bloom')
title = 'Synthetic-Study'
data = np.load(out/'geometry.npz',allow_pickle=False)


def material(name, tone, metallic, rough, coat=0):
    c = [((v/255+.055)/1.055)**2.4 for v in bytes.fromhex(tone.lstrip('#'))]+[1]
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    mat.diffuse_color = c
    shader = mat.node_tree.nodes.get('Principled BSDF')
    for prop,value in [('Base Color',c),('Metallic',metallic),('Roughness',rough),('Coat Weight',coat)]:
        shader.inputs[prop].default_value = value
    return mat


def add(name, block, group, pos, mat=None):
    obj = bpy.data.objects.new(name,block)
    group.objects.link(obj)
    obj.location = pos
    if mat:
        block.materials.append(mat)
    return obj


def pedestal(group, pos, radius, height, bevel, mat, name):
    curve = bpy.data.curves.new(name,'CURVE')
    curve.dimensions = '2D'
    curve.fill_mode = 'BOTH'
    curve.extrude = height/2-bevel
    curve.bevel_depth = bevel
    curve.bevel_resolution = 4
    curve.resolution_u = 40
    spline = curve.splines.new('BEZIER')
    spline.bezier_points.add(3)
    spline.use_cyclic_u = True
    for p,(x,y) in zip(spline.bezier_points,((1,0),(0,1),(-1,0),(0,-1))):
        r = radius-bevel
        p.co = (r*x,r*y,0)
        p.handle_left = (r*(x+.552285*y),r*(y-.552285*x),0)
        p.handle_right = (r*(x-.552285*y),r*(y+.552285*x),0)
    add(name,curve,group,pos,mat).hide_select = True


def build():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    group = bpy.data.collections.new('01   /   Synthetic surfaces')
    stage = bpy.data.collections.new('02   /   Studio lighting and stands')
    for collection in (group,stage):
        scene.collection.children.link(collection)
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'MILLIMETERS'
    scene.unit_settings.scale_length = 1
    scene['Study'] = 'Geometric calibration from 112 synthetic slices. No patient data or anatomy.'
    palette = json.loads((root/'evidence/palette.json').read_text())
    ink = material('Ink enamel','#213047',.32,.29)
    brass = material('Champagne inlay','#CF9861',.66,.24)
    ground = material('Midnight velvet','#131C2A',.08,.52)
    pedestal(stage,(0,0,-.011),1.,.004,0.,ground,'Backdrop')
    for i,(name,key) in enumerate(zip(names,('Left','Top','Right'))):
        vertices, faces = data[name],data[name+'_tri']
        center = (vertices.min(0)+vertices.max(0))/2
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata((vertices-center).tolist(),[],faces.tolist())
        if mesh.validate():
            raise ValueError('invalid geometry')
        mesh.update()
        mesh.polygons.foreach_set('use_smooth',np.ones(len(faces),bool))
        mesh.normals_split_custom_set_from_vertices(data[name+'_normals'].tolist())
        mat = material(name+'   /   Porcelain',palette[key],.25,.245,.32)
        obj = add(name,mesh,group,center,mat)
        obj['Source'] = 'AS-233  /  Synthetic calibration'
        obj['Surface'] = 'Interpolated half-step. No decimation or smoothing of vertex positions.'
        x,y = [(-.069,-.004),(0,.007),(.069,-.005)][i]
        top = vertices[:,2].min()-.00003
        pedestal(stage,(x,y,-.0075),.029,.003,.0005,ink,name+' foot')
        pedestal(stage,(x,y,-.0056),.030,.0008,.00012,brass,name+' inlay')
        pedestal(stage,(x,y,(top-.0052)/2),.031,top+.0052,.0008,ink,name+' base')
    target = Vector((0,0,.032))
    def aim(o):
        o.rotation_euler = (target-o.location).to_track_quat('-Z','Y').to_euler()
    cam = add('Gallery view',bpy.data.cameras.new('Gallery'),stage,(.044,-.38,.184))
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = .254
    cam.data.clip_start = .001
    aim(cam)
    scene.camera = cam
    for name,pos,energy,size,tone in [
        ('Softbox',(-.13,-.14,.24),1.55,.17,(1,.93,.83)),
        ('Fill',(.16,-.10,.105),.56,.14,(.78,.85,1)),
        ('Edge',(.06,.15,.145),1.8,.12,(.69,.87,1)),
        ('Accent',(-.19,.07,.063),.39,.09,(.50,.83,1))]:
        lamp = add(name,bpy.data.lights.new(name,'AREA'),stage,pos)
        lamp.data.energy, lamp.data.size, lamp.data.color = energy,size,tone
        lamp.data.shape = 'DISK'
        aim(lamp)
    scene.world = bpy.data.worlds.new('Ink')
    scene.world.color = (.095,.12,.18)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 24
    scene.cycles.max_bounces = 6
    scene.cycles.use_denoising = True
    scene.render.resolution_x,scene.render.resolution_y = 1600,960
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = '//'+title+'.png'
    scene.render.use_overwrite = False
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                sp=area.spaces.active
                sp.shading.color_type='MATERIAL'
                sp.overlay.show_overlays=False
                sp.clip_start=.0001
                sp.region_3d.view_location=target
                sp.region_3d.view_distance=.20
                sp.region_3d.view_perspective='CAMERA'
    bpy.context.view_layer.objects.active = scene.objects['Helix']
    bpy.ops.wm.save_as_mainfile(filepath=str(out/(title+'.blend')))



def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_mesh(obj, source, triangles, expected_euler):
    import bmesh
    mesh = obj.data
    require(obj.visible_get() and not obj.hide_select and not obj.modifiers, 'editable surface')
    require(mesh.has_custom_normals, 'shading normals')
    require(len(mesh.vertices)==len(source) and len(mesh.polygons)==len(triangles), 'topology')
    require(len(mesh.loops)==3*len(triangles), 'triangles')
    faces = np.empty(triangles.shape,np.int32)
    mesh.loops.foreach_get('vertex_index',faces.ravel())
    np.testing.assert_array_equal(faces,triangles)
    local = np.empty(source.shape,np.float32)
    mesh.vertices.foreach_get('co',local.ravel())
    m = np.asarray(obj.matrix_world,dtype=float)
    world = local@m[:3,:3].T + m[:3,3]
    delta = np.linalg.norm(world-source,axis=1).max()*1000
    require(delta < .0001,'vertex displacement')
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        require(all(e.is_manifold and e.is_contiguous for e in bm.edges), 'open or inconsistent edges')
        require(all(v.is_manifold for v in bm.verts), 'non-manifold vertices')
        euler = len(bm.verts)-len(bm.edges)+len(bm.faces)
        require(euler==expected_euler, 'unexpected topology')
        bm.verts.ensure_lookup_table()
        stack = [bm.verts[0]]
        seen = set(stack)
        while stack:
            v = stack.pop()
            for edge in v.link_edges:
                other = edge.other_vert(v)
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
        require(len(seen)==len(bm.verts),'disconnected pieces')
    finally:
        bm.free()
    a,b,c = world[faces].transpose(1,0,2)
    normals = np.cross(b-a,c-a)
    require(np.all(np.linalg.norm(normals,axis=1)>0),'degenerate face')
    volume = np.einsum('ij,ij->',normals,a)*1e9/6
    require(volume>0,'inward surface')
    return world,dict(vertices=len(world),triangles=len(faces),max_vertex_mm=float(delta),
                      euler=euler,volume_mm3=float(volume))


def verify():
    require(scene.unit_settings.system=='METRIC' and scene.unit_settings.scale_length==1,'scale')
    require({o.name for o in scene.objects if o.type=='MESH'}==set(names),'mesh set')
    require(not bpy.data.libraries and not bpy.data.texts,'unexpected external file or script')
    source = [data[n] for n in names]
    current, report = [], {}
    for n,points,euler in zip(names,source,(0,2,2)):
        verts,report[n] = check_mesh(scene.objects[n],points,data[n+'_tri'],euler)
        current.append(verts)
    marks = {'left': (0,source[0][:,0].argmin()),'right': (2,source[2][:,0].argmax()),
             'top': (1,source[1][:,2].argmax()),'front': (1,source[1][:,1].argmin())}
    def record(shapes):
        # Existing checker slot names only. All inputs are geometric solids.
        keys = ('kidney_left','spleen','kidney_right')
        bounds = {key:(np.stack((v.min(0),v.max(0)),axis=1).ravel()*1000).tolist()
                  for key,v in zip(keys,shapes)}
        points = {k:(shapes[i][j]*1000).tolist() for k,(i,j) in marks.items()}
        return dict(points=points,bounds=bounds)
    ref = record(source)
    report['comparison'] = compare_geometry(ref,record(current))
    require(report['comparison']['passed'],'world comparison')
    for fault in (lambda a:a*[-1,1,1],lambda a:a*.01,lambda a:a+[.0006,0,0]):
        require(not compare_geometry(ref,record([fault(v) for v in current]))['passed'],'missed fault')
    (out/'reopen.json').write_text(json.dumps(report,indent=2)+'\n')


if mode == 'verify':
    verify()
elif mode == 'build':
    build()
elif mode == 'render':
    bpy.ops.render.render(write_still=True)
else:
    raise ValueError('unknown mode')
