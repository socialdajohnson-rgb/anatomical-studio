"""Blender stage of the per-case runner: build, verify after reopen, render.

blender -b [Case.blend] --python case_scene.py -- MODE RUN_DIR

Scene layout (metres; RAS mm x 0.001, Blender X/Y/Z = patient Right/Anterior/Superior):
  Structures         display copies, one object per piece, own mesh copy + material
  Source meshes      the raw OBJ imports, unmodified, hidden, no material
  Scan overlays      axial, coronal and sagittal scan planes at their physical position
  Scan frame         empty whose matrix is voxel index -> world, plus stored affines
  Studio             camera and lights
Styling lives only on display copies, so deleting a material or modifier is a reset and
the Source meshes stay as the reference for unchanged geometry.
"""
from pathlib import Path
import json
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

mode, run = sys.argv[sys.argv.index('--') + 1:]
run = Path(run).resolve()
out = run / '06-scene'
meshes = json.loads((run / '04-meshes' / 'meshes.json').read_text())['meshes']
frame = json.loads((run / '01-import' / 'import.json').read_text())
overlay_meta = json.loads((run / '05-overlays' / 'overlays.json').read_text())
truth_path = run / '00-source' / 'truth.json'
missing = json.loads((run / '02-segment' / 'segment.json').read_text()).get('missing', [])
CASE = run.name.split('.')[1] if run.name.count('.') else 'case'
COLL = ('Structures', 'Source meshes', 'Scan overlays', 'Scan frame', 'Studio')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_obj(path):
    v, f = [], []
    for line in path.read_text().splitlines():
        if line.startswith('v '):
            v.append([float(x) for x in line.split()[1:]])
        elif line.startswith('f '):
            f.append([int(x) - 1 for x in line.split()[1:]])
    return np.array(v), np.array(f)


def world_vertices(obj):
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get('co', co)
    m = np.array(obj.matrix_world)
    return co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def faces_of(obj):
    f = np.empty(len(obj.data.loops), np.int64)
    obj.data.loops.foreach_get('vertex_index', f)
    require(all(len(p.vertices) == 3 for p in obj.data.polygons), 'triangles only')
    return f.reshape(-1, 3)


def colour(text):
    return [float(x) for x in text.split()] + [1.0]


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = f'Case {CASE}'
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'MILLIMETERS'
    groups = {}
    for name in COLL:
        groups[name] = bpy.data.collections.new(name)
        scene.collection.children.link(groups[name])
    layer = bpy.context.view_layer
    for rec in meshes:
        layer.active_layer_collection = layer.layer_collection.children['Source meshes']
        before = set(bpy.data.objects)
        result = bpy.ops.wm.obj_import(filepath=str(run / '04-meshes' / rec['file']), global_scale=.001,
                                       forward_axis='Y', up_axis='Z', validate_meshes=False)
        require(result == {'FINISHED'}, f"import {rec['file']}")
        new, = set(bpy.data.objects) - before
        new.name = new.data.name = 'Source ' + rec['object']
        new['sha256'] = rec['sha256']
        new.hide_render = True
        shown = bpy.data.objects.new(rec['object'], new.data.copy())
        shown.data.name = rec['object']
        shown.matrix_world = new.matrix_world
        groups['Structures'].objects.link(shown)
        mat = bpy.data.materials.new(rec['object'])
        mat.diffuse_color = colour(rec['colour'])
        bsdf = mat.node_tree.nodes['Principled BSDF']
        bsdf.inputs['Base Color'].default_value = colour(rec['colour'])
        bsdf.inputs['Roughness'].default_value = .42
        bsdf.inputs['Coat Weight'].default_value = .25
        shown.data.materials.append(mat)
        shown.data.polygons.foreach_set('use_smooth', np.ones(len(shown.data.polygons), bool))
        for key in ('label', 'piece', 'pieces', 'sha256'):
            shown[key] = rec[key]
        shown['review'] = 'pending'
        shown['source_object'] = new.name
    for name in [o.name for o in groups['Source meshes'].objects]:
        bpy.data.objects[name].hide_set(True)
    # Scan frame: voxel XYZ index -> world metres.
    ras = np.array(frame['xyz_to_ras'])
    holder = bpy.data.objects.new('Scan frame', None)
    holder.empty_display_type = 'ARROWS'
    holder.matrix_world = Matrix((ras * [[.001], [.001], [.001], [1]]).tolist())
    holder['xyz_to_ras_mm'] = json.dumps(frame['xyz_to_ras'])
    holder['xyz_to_lps_mm'] = json.dumps(frame['xyz_to_lps'])
    holder['shape_zyx'] = frame['shape_zyx']
    holder['source_manifest_sha256'] = frame['source_manifest_sha256']
    groups['Scan frame'].objects.link(holder)
    planes = np.load(run / '05-overlays' / 'overlays.npz')
    for name in ('axial', 'coronal', 'sagittal'):
        img_data, meta = planes[name], overlay_meta[name]
        H, W = img_data.shape
        img = bpy.data.images.new('Scan ' + name, W, H, alpha=False)
        img.colorspace_settings.name = 'Non-Color'
        rgba = np.ones((H, W, 4), np.float32)
        rgba[..., :3] = img_data[..., None]
        img.pixels.foreach_set(rgba.ravel())
        img.pack()
        mesh = bpy.data.meshes.new('Scan ' + name)
        mesh.from_pydata((np.array(meta['corners_ras']) * .001).tolist(), [], [[0, 1, 2, 3]])
        uv = mesh.uv_layers.new(name='UVMap')
        uv.data.foreach_set('uv', [0, 0, 1, 0, 1, 1, 0, 1])
        mat = bpy.data.materials.new('Scan ' + name)
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        nodes.remove(nodes['Principled BSDF'])
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = img
        tex.interpolation = 'Closest'
        emit = nodes.new('ShaderNodeEmission')
        clear = nodes.new('ShaderNodeBsdfTransparent')
        mix = nodes.new('ShaderNodeMixShader')
        mix.inputs['Fac'].default_value = .45  # see the structures through the planes
        links.new(tex.outputs['Color'], emit.inputs['Color'])
        links.new(emit.outputs['Emission'], mix.inputs[1])
        links.new(clear.outputs['BSDF'], mix.inputs[2])
        links.new(mix.outputs['Shader'], nodes['Material Output'].inputs['Surface'])
        mesh.materials.append(mat)
        obj = bpy.data.objects.new('Scan ' + name, mesh)
        obj.hide_select = True
        groups['Scan overlays'].objects.link(obj)
    studio(scene, groups['Studio'])
    scene['case'] = CASE
    scene['missing'] = ', '.join(missing) or 'none'  # not found by segmentation; never filled in
    scene['note'] = ('Pipeline output. Shapes are estimates from segmentation, provisional until reviewed. '
                     'Not for diagnosis.')
    out.mkdir()
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'Case-{CASE}.blend'))
    (out / 'build.json').write_text(json.dumps(report(), indent=2, sort_keys=True) + '\n')


def studio(scene, group):
    objs = [o for o in scene.objects if o.users_collection[0].name == 'Structures']
    pts = np.vstack([world_vertices(o) for o in objs])
    lo, hi = pts.min(0), pts.max(0)
    centre = Vector(((lo + hi) / 2).tolist())

    def camera(name, direction, scale):
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        cam.data.type = 'ORTHO'
        cam.data.ortho_scale = scale
        cam.data.clip_end = 10
        cam.location = centre + Vector(direction).normalized() * 1.5
        cam.rotation_euler = (centre - cam.location).to_track_quat('-Z', 'Y').to_euler()
        group.objects.link(cam)
        return cam
    span = hi - lo
    # Anterior view: patient left appears on the viewer's right.
    scene.camera = camera('Front view', (0, 1, 0), 1.3 * max(span[0], span[2] * 4 / 3))
    camera('Overlay view', (-.55, .75, .45), .42)
    for name, d, energy, size in (('Key', (-.4, .8, .6), 6, .4), ('Fill', (.7, .5, .1), 2.5, .5),
                                  ('Rim', (.2, -.8, .5), 4, .3)):
        lamp = bpy.data.objects.new(name, bpy.data.lights.new(name, 'AREA'))
        lamp.data.energy, lamp.data.size = energy, size
        lamp.location = centre + Vector(d).normalized() * .6
        lamp.rotation_euler = (centre - lamp.location).to_track_quat('-Z', 'Y').to_euler()
        group.objects.link(lamp)
    scene.world = bpy.data.worlds.new('Backdrop')
    scene.world.color = (.035, .04, .05)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 32
    scene.render.resolution_x, scene.render.resolution_y = 1280, 960
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'Standard'


def report():
    scene = bpy.context.scene
    return {o.name: dict(vertices=len(o.data.vertices), faces=len(o.data.polygons),
                         collection=o.users_collection[0].name)
            for o in scene.objects if o.type == 'MESH'}


def verify():
    scene = bpy.context.scene
    objects = scene.objects
    require([c.name for c in scene.collection.children] == list(COLL), 'collections')
    require(not bpy.data.libraries and not bpy.data.texts, 'unexpected external file or script')
    names = [r['object'] for r in meshes]
    require(sorted(o.name for o in bpy.data.collections['Structures'].objects) == sorted(names), 'structure set')
    result = dict(case=CASE, structures={}, checks={}, missing=missing)
    require(bpy.context.scene['missing'] == (', '.join(missing) or 'none'), 'missing flag lost')
    worst = 0.0
    for rec in meshes:
        shown, source = objects[rec['object']], objects['Source ' + rec['object']]
        require(shown.type == 'MESH' and shown.visible_get() and not shown.hide_select, f"{rec['object']} editable")
        shown.hide_set(True)
        require(not shown.visible_get() and all(o.visible_get() for o in bpy.data.collections['Structures'].objects
                                                if o != shown), f"{rec['object']} hides independently")
        shown.hide_set(False)
        require(not source.visible_get() and source.hide_render and not source.data.materials, 'source untouched')
        require(source.data != shown.data, 'display copy shares source mesh')
        v_obj, f_obj = read_obj(run / '04-meshes' / rec['file'])
        for obj in (source, shown):
            w = world_vertices(obj) * 1000
            require(len(w) == len(v_obj), f'{obj.name} vertex count')
            # The importer may reorder vertices: pair each with its nearest OBJ vertex,
            # require a one-to-one pairing, then compare faces and winding.
            tree = KDTree(len(v_obj))
            for i, p in enumerate(v_obj):
                tree.insert(p, i)
            tree.balance()
            remap = np.array([tree.find(p)[1] for p in w])
            require(len(set(remap.tolist())) == len(w), f'{obj.name} vertex pairing')
            worst = max(worst, float(np.abs(w - v_obj[remap]).max()))
            faces = remap[faces_of(obj)]
            canon = lambda f: sorted(tuple(np.roll(t, -int(np.argmin(t)))) for t in f)
            require(canon(faces) == canon(f_obj), f'{obj.name} faces or winding')
        bm = bmesh.new()
        bm.from_mesh(shown.data)
        manifold = all(e.is_manifold and e.is_contiguous for e in bm.edges)
        volume = bm.calc_volume(signed=True) * shown.matrix_world.determinant() * 1e9
        bm.free()
        require(manifold and volume > 0, f"{rec['object']} closed, outward")
        result['structures'][rec['object']] = dict(vertices=len(v_obj), faces=len(f_obj),
                                                   volume_mm3=round(volume, 3), review='pending')
    result['checks']['max_vertex_displacement_mm'] = worst
    require(worst < 1e-3, 'vertex displacement')
    # Side check that holds for any case: kidney_left lies at lower RAS x than kidney_right.
    cx = {r['label']: r['centroid_ras'][0] for r in meshes if r['piece'] == 1}
    if {'kidney_left', 'kidney_right'} <= set(cx):
        require(cx['kidney_left'] < cx['kidney_right'], 'left/right swap')
        result['checks']['kidney_sides'] = 'left kidney on patient left'
    result['checks']['overlays'] = check_overlays()
    if truth_path.exists():
        result['checks']['synthetic_truth'] = check_truth()
    (out / 'verification').mkdir(exist_ok=True)
    (out / 'verification' / 'reopen.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    build_counts = json.loads((out / 'build.json').read_text())
    require(build_counts == report(), 'counts changed between build and reopen')


def check_overlays():
    """Each scan plane, read back from Blender, must show the scan voxel at its world position."""
    labels = np.load(run / '05-overlays' / 'labels.npz')['labels']
    ras = np.array(frame['xyz_to_ras'])
    inv = np.linalg.inv(ras)
    out = {}
    for name in ('axial', 'coronal', 'sagittal'):
        obj = bpy.context.scene.objects['Scan ' + name]
        img = obj.data.materials[0].node_tree.nodes['Image Texture'].image
        W, H = img.size
        px = np.empty(W * H * 4, np.float32)
        img.pixels.foreach_get(px)
        grey = px.reshape(H, W, 4)[..., 0]
        corner = {tuple(np.round(obj.data.uv_layers[0].data[i].uv, 6)): obj.data.loops[i].vertex_index
                  for i in range(4)}
        w = world_vertices(obj) * 1000
        p00, p10, p11, p01 = (w[corner[k]] for k in ((0, 0), (1, 0), (1, 1), (0, 1)))
        u = (np.arange(W) + .5) / W
        v = (np.arange(H) + .5) / H
        U, V = np.meshgrid(u, v)
        pts = (p00 * ((1 - U) * (1 - V))[..., None] + p10 * (U * (1 - V))[..., None]
               + p11 * (U * V)[..., None] + p01 * ((1 - U) * V)[..., None])
        vox = pts @ inv[:3, :3].T + inv[:3, 3]
        off = float(np.abs(vox - np.round(vox)).max())
        require(off < 1e-3, f'{name} plane is off the voxel centres by {off}')
        x, y, z = np.round(vox).astype(int).transpose(2, 0, 1)
        lab = labels[z, y, x] > 0
        agree = lambda g: float((lab == ((g > .65) & (g < .95))).mean())  # 115-215 HU at W400/L40
        controls = dict(flip_u=agree(grey[:, ::-1]), flip_v=agree(grey[::-1]), shift_1=agree(np.roll(grey, 1, 1)))
        out[name] = dict(pixels=int(W * H), labelled=int(lab.sum()), agreement=agree(grey),
                         controls=controls, max_voxel_offset=off)
        if truth_path.exists():
            # Synthetic organ intensities are exact, so labels and pixels must agree, and a
            # flipped or shifted image must not.
            require(out[name]['agreement'] > .999, f'{name} overlay does not match the labels')
            require(max(controls.values()) < .999, f'{name} overlay check cannot see a flip or shift')
    return out


def check_truth():
    expected = json.loads(truth_path.read_text())['expected']
    agg = {}
    for rec in meshes:
        obj = bpy.context.scene.objects[rec['object']]
        w = world_vertices(obj) * 1000
        a, b, c = w[faces_of(obj)].transpose(1, 0, 2)
        vol6 = np.einsum('ij,ij->i', a, np.cross(b - a, c - a))
        s = agg.setdefault(rec['label'], [0.0, np.zeros(3)])
        s[0] += vol6.sum() / 6
        s[1] += ((a + b + c) * vol6[:, None]).sum(0) / 24
    res = {}
    for label, (vol, moment) in agg.items():
        e = expected[label]
        want = np.array(e['centroid_lps']) * [-1, -1, 1]
        err = float(np.linalg.norm(moment / vol - want))
        rel = float(vol / e['volume_mm3'] - 1)
        require(err < .5 and abs(rel) < .02, f'{label} placement {err:.3f} mm, volume {rel:+.3%}')
        res[label] = dict(centroid_error_mm=round(err, 4), volume_error=round(rel, 5))
    return res


def render():
    scene = bpy.context.scene
    overlays = bpy.data.collections['Scan overlays']
    for obj in overlays.objects:
        obj.hide_render = True
    scene.camera = scene.objects['Front view']
    scene.render.filepath = str(out / 'verification' / 'front.png')
    bpy.ops.render.render(write_still=True)
    for obj in overlays.objects:
        obj.hide_render = False
    scene.camera = scene.objects['Overlay view']
    scene.render.filepath = str(out / 'verification' / 'overlays.png')
    bpy.ops.render.render(write_still=True)


{'build': build, 'verify': verify, 'render': render}[mode]()
