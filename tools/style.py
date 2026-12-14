"""Apply validated Qwen colors to a separate, viewable Blender copy of the phantom."""
import bpy, json, sys
from mathutils import Vector
from pathlib import Path

root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[-1]).resolve()
if not out.is_dir() or any(out.iterdir()):raise ValueError('Supply an empty output directory')
scene=bpy.context.scene
def linear(s):
    return [((v/255+.055)/1.055)**2.4 for v in bytes.fromhex(s[1:])]+[1]
def material(name,color,metallic,roughness):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    mat.diffuse_color=linear(color)
    bs=mat.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=mat.diffuse_color
    bs.inputs['Metallic'].default_value=metallic
    bs.inputs['Roughness'].default_value=roughness
    return mat
colors=json.loads((root/'evidence/palette.json').read_text())
center=Vector((-.005, .004, .030))
def aim(o,p):
    o.rotation_euler=(Vector(p)-o.location).to_track_quat('-Z','Y').to_euler()
for name,clr in colors.items():
    obj=scene.objects[name]
    obj.data.materials.append(material(name+' • Qwen',clr,0.14,.25))
# Ground guides and lights are display-only. Source vertices and transforms stay intact.
def stroke(name,points,width,mat):
    crv=bpy.data.curves.new(name,'CURVE')
    crv.dimensions='3D'
    crv.bevel_depth=width
    crv.bevel_resolution=2
    path=crv.splines.new('POLY')
    path.points.add(len(points)-1)
    for vert,point in zip(path.points,points):vert.co=(*point,1)
    obj=bpy.data.objects.new(name,crv)
    scene.collection.objects.link(obj)
    crv.materials.append(mat)
    obj.hide_select=True
floor=-.012
bpy.ops.mesh.primitive_plane_add(size=3,location=(0,0,floor))
base=bpy.context.object
base.name='Display grid'
base.data.materials.append(material('Slate','#102331',.08,.59))
base.hide_select=True
grid=material('Grid','#345365',.05,.57)
for n in range(-15,16):
    v=n*.01
    stroke('X',[(v,-.15,floor), (v,.15,floor)],.000032,grid)
    stroke('Y',[(-.15,v,floor), (.15,v,floor)],.000032,grid)
for name in colors:
    obj=scene.objects[name]
    x,y,z=sum([obj.matrix_world @ v.co for v in obj.data.vertices],Vector())/8
    stroke('Projection '+name,[(x,y,floor),(x,y,z)],.00012,obj.data.materials[0])
    bpy.ops.mesh.primitive_cylinder_add(vertices=40,radius=.001,depth=.0003,location=(x,y,floor))
    bpy.context.object.data.materials.append(obj.data.materials[0])
    bpy.context.object.hide_select=True
bpy.ops.object.camera_add(location=(.068,-.27,.136))
cam=bpy.context.object
cam.data.type='ORTHO'
cam.data.ortho_scale=.122
cam.data.clip_start=.001
aim(cam,center)
scene.camera=cam
for loc,energy,size,color in [((-.065,-.07,.136),.34,.115,(1,.93,.87)),((.12,-.02,.08),.17,.12,(.7,.81,1)),((-.02,.10,.10),.29,.10,(.7,.91,1))]:
    bpy.ops.object.light_add(type='AREA',location=loc)
    light=bpy.context.object
    light.data.energy=energy
    light.data.shape='DISK'
    light.data.size=size
    light.data.color=color
    aim(light,center)
scene.world=bpy.data.worlds.new('Studio')
scene.world.color=(.13,.16,.2)
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=12
scene.cycles.use_denoising=True
scene.render.resolution_x=1040
scene.render.resolution_y=880
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.filepath='//Calibration.png'
scene.render.use_overwrite=False
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            sp=area.spaces.active
            sp.shading.color_type='MATERIAL'
            sp.overlay.show_overlays=False
            sp.clip_start=.0001
            sp.region_3d.view_location=center
            sp.region_3d.view_distance=.12
            sp.region_3d.view_perspective='CAMERA'
bpy.ops.object.select_all(action='DESELECT')
bpy.ops.wm.save_as_mainfile(filepath=str(out/'Calibration.blend'))
bpy.ops.render.render(write_still=True)
