"""Render the reopened synthetic scene in memory using a fitted orthographic camera."""
import bpy, socket
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
assert __debug__ and {n for _,n in socket.if_nameindex()}=={'lo'}
scene=bpy.context.scene
assert sorted(o.name for o in scene.objects)==['Step','Tower','Wing']
points=[o.matrix_world@v.co for o in scene.objects for v in o.data.vertices]
def midpoint(points):
    return Vector([(min(axis)+max(axis))/2 for axis in zip(*points)])

center=midpoint(points)
def place(name,data,offset):
    obj=bpy.data.objects.new(name,data)
    scene.collection.objects.link(obj)
    obj.location=center+Vector(offset)
    obj.rotation_euler=(-Vector(offset)).to_track_quat('-Z','Y').to_euler()
    return obj

scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=32
scene.cycles.use_denoising=True
scene.render.film_transparent=True
scene.render.resolution_percentage=100
scene.render.resolution_x=720
scene.render.resolution_y=540
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.render.filepath='/verification/preview.png'
data=bpy.data.cameras.new('Preview')
data.type='ORTHO'
data.clip_start=.001
data.clip_end=1
cam=place('Preview',data,(.068,-.17,.093))
scene.camera=cam
for number,(offset,power) in enumerate([((-.05,-.08,.095),.14),((.06,-.04,.01),.04),((.01,.08,.07),.28)]):
    light=bpy.data.lights.new(str(number),'AREA')
    light.energy=power
    light.size=.08
    place(str(number),light,offset)
bpy.context.view_layer.update()
local=[cam.matrix_world.inverted()@v for v in points]
mid=midpoint(local)
cam.location+=cam.rotation_euler.to_matrix()@Vector((mid.x,mid.y,0))
data.ortho_scale=1.20*max(max(v.x for v in local)-min(v.x for v in local),
                           (max(v.y for v in local)-min(v.y for v in local))*720/540)
bpy.context.view_layer.update()
coords=[world_to_camera_view(scene,cam,p) for p in points]
assert all(.08<x<.92 and .08<y<.92 and data.clip_start<z<data.clip_end for x,y,z in coords)
assert bpy.ops.render.render(write_still=True)=={'FINISHED'}
image=bpy.data.images.load(scene.render.filepath)
assert tuple(image.size)==(720,540)
pixels=image.pixels[:]
# Opaque pixels in teal, amber and blue must survive the render.
counts=[0,0,0]
for i in range(0,len(pixels),4):
    r,g,b,a=pixels[i:i+4]
    if a>.99:
        counts[0]+=min(g,b)>r+.04
        counts[1]+=r>g+.04 and g>b+.04
        counts[2]+=b>max(r,g)+.04
assert min(counts)>2000,counts
alpha=pixels[3::4]
assert 0.05<sum(alpha)/len(alpha)<0.75
assert all(alpha[i]==0 for i in range(len(alpha)) if i%720 in (0,719) or i//720 in (0,539))
print('PASS | Framed preview',len(coords),'vertices')
