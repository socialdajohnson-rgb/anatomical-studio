"""Full-anatomy Blender scene with three sliding section planes.

blender -b [Anatomy.blend] --python anatomy_scene.py -- MODE RUN_DIR    MODE: build, verify, render

World frame: metres, X = patient Right, Y = Anterior, Z = Superior (RAS mm x 0.001).
Each structure is one object with a smooth display surface (its mask blurred 1.2 mm,
surface at 0.5). The unmodified raw voxel mesh of every structure is kept in the excluded
collection 'Raw voxel surfaces (reference)'. Colour and cutting are reversible styling.
Section planes: 'Slice X (sagittal)', 'Slice Y (coronal)', 'Slice Z (axial)'. Drag one
along its axis (it is locked to that axis). Its 'cut' property removes anatomy on one
side: 1 = + side (right, front or top), -1 = - side, 0 = no cut. The plane shows the CT
slice at its position, coloured by tissue (air, lung, fat, soft tissue, contrast-bright,
bone) so wall and layer thickness reads directly, and tinted by segment colour; outside the
body outline the plane is clear.
Controls (object 'Controls'): tissue_colour (0 grey .. 1 tissue colours), window and level
(HU), label_tint, skin_opacity, organ_opacity and plane_opacity (0..1). Lower organ_opacity to see the 'Interior detail' objects inside
organs: CT-intensity layers (brighter, darker, dense) found inside each organ outline.
View in Material Preview or Rendered shading; Solid shading ignores the cut shader.
"""
from pathlib import Path
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

mode, run = sys.argv[sys.argv.index('--') + 1:]
run = Path(run).resolve()
sys.path.insert(0, str(Path(__file__).resolve().parent))
import anatomy_palette as pal  # noqa: E402

out = run / '06-scene'
CASE = run.name.split('.')[1]
meshes = json.loads((run / '04-meshes' / 'meshes.json').read_text())
_interior = run / '04-meshes' / 'interior.json'
interior = json.loads(_interior.read_text()) if _interior.exists() else dict(meshes=[], failed={})
RECORDS = meshes['meshes'] + interior['meshes']
frame = json.loads((run / '01-import' / 'import.json').read_text())
segs = json.loads((run / '02-segment' / 'labels.json').read_text())
atlas = json.loads((run / '05-atlas' / 'atlas.json').read_text())
RAS = np.array(frame['xyz_to_ras'])
Z, Y, X = frame['shape_zyx']
PLANES = (('Slice X (sagittal)', 0), ('Slice Y (coronal)', 1), ('Slice Z (axial)', 2))
RAW = 'Raw voxel surfaces (reference)'
SMOOTH = 'mask blurred 1.2 mm, iso 0.5'
TISSUES = tuple((hu, rgb) for _, hu, rgb in pal.TISSUES)  # colours on the planes, by HU lower bound
SOURCE = pal.SOURCE


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def volume_bounds():
    """World (m) min/max of the scan volume including half-voxel borders."""
    c = np.array([[x, y, z, 1] for x in (-.5, X - .5) for y in (-.5, Y - .5) for z in (-.5, Z - .5)])
    w = (c @ RAS.T)[:, :3] * .001
    return w.min(0), w.max(0)


def driver(target_id, path, source, prop, index=-1):
    fc = target_id.driver_add(path, index) if index >= 0 else target_id.driver_add(path)
    d = fc.driver
    d.type = 'AVERAGE'  # not a Python expression: works with auto-run scripts disabled
    var = d.variables.new()
    var.type = 'SINGLE_PROP'
    var.targets[0].id = source
    var.targets[0].data_path = f'["{prop}"]'
    return fc


def math_node(nodes, op, a=None, b=None, links=None, value=None):
    n = nodes.new('ShaderNodeMath')
    n.operation = op
    for i, x in enumerate((a, b)):
        if x is None:
            continue
        if isinstance(x, (int, float)):
            n.inputs[i].default_value = x
        else:
            links.new(x, n.inputs[i])
    return n.outputs[0]


def cut_group(planes):
    """Shader group: Fac = 1 where any plane with cut != 0 removes this point."""
    g = bpy.data.node_groups.new('Section cut', 'ShaderNodeTree')
    g.interface.new_socket('Fac', in_out='OUTPUT', socket_type='NodeSocketFloat')
    nodes, links = g.nodes, g.links
    out_node = nodes.new('NodeGroupOutput')
    acc = None
    for plane in planes:
        tc = nodes.new('ShaderNodeTexCoord')
        tc.object = plane
        sep = nodes.new('ShaderNodeSeparateXYZ')
        links.new(tc.outputs['Object'], sep.inputs[0])
        val = nodes.new('ShaderNodeValue')
        val.name = 'cut ' + plane.name
        driver(g, f'nodes["{val.name}"].outputs[0].default_value', plane, 'cut')
        side = math_node(nodes, 'MULTIPLY', sep.outputs['Z'], val.outputs[0], links)
        gone = math_node(nodes, 'GREATER_THAN', side, 0.0, links)
        acc = gone if acc is None else math_node(nodes, 'MAXIMUM', acc, gone, links)
    links.new(acc, out_node.inputs['Fac'])
    return g


def structure_material(name, rgb, group, controls):
    mat = bpy.data.materials.new(pal.pretty(name))
    mat.diffuse_color = (*rgb, 1)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*rgb, 1)
    bsdf.inputs['Roughness'].default_value = .5 if name != 'body' else .65
    bsdf.inputs['Coat Weight'].default_value = .15
    if pal.group(name) == 'Skeletal system':
        bsdf.inputs['Roughness'].default_value = .62
    clear = nodes.new('ShaderNodeBsdfTransparent')
    mix = nodes.new('ShaderNodeMixShader')
    cut = nodes.new('ShaderNodeGroup')
    cut.node_tree = group
    fac = cut.outputs['Fac']
    prop = None if '__' in name else 'skin_opacity' if name == 'body' else 'organ_opacity'
    if prop:
        opacity = nodes.new('ShaderNodeValue')
        opacity.name = prop
        driver(mat.node_tree, f'nodes["{prop}"].outputs[0].default_value', controls, prop)
        see_through = math_node(nodes, 'SUBTRACT', 1.0, opacity.outputs[0], links)
        fac = math_node(nodes, 'MAXIMUM', fac, see_through, links)
    links.new(fac, mix.inputs['Fac'])
    links.new(bsdf.outputs['BSDF'], mix.inputs[1])
    links.new(clear.outputs['BSDF'], mix.inputs[2])
    links.new(mix.outputs['Shader'], nodes['Material Output'].inputs['Surface'])
    mat.use_transparent_shadow = True
    return mat


def atlas_image(name, array, colorspace):
    H, W = array.shape[:2]
    img = bpy.data.images.new(name, W, H, alpha=True)
    img.colorspace_settings.name = colorspace
    rgba = np.empty((H, W, 4), np.float32)
    if array.ndim == 2:
        rgba[..., :3] = (array / 255.)[..., None]
        rgba[..., 3] = 1
    else:
        rgba[:] = array / 255.
    img.pixels.foreach_set(rgba.ravel())
    del rgba
    img.alpha_mode = 'CHANNEL_PACKED'
    img.pack()
    return img


def section_material(scan_frame, ct, lab, controls):
    """CT (and label tint) at any point, read from the axial atlas via scan-frame voxel coords."""
    mat = bpy.data.materials.new('Section CT')
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.remove(nodes['Principled BSDF'])
    tc = nodes.new('ShaderNodeTexCoord')
    tc.object = scan_frame
    sep = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tc.outputs['Object'], sep.inputs[0])
    C, R = atlas['cols'], atlas['rows']
    inside, idx = None, []
    for comp, n in zip(('X', 'Y', 'Z'), (X, Y, Z)):
        p = sep.outputs[comp]
        lo = math_node(nodes, 'GREATER_THAN', p, -.5, links)
        hi = math_node(nodes, 'LESS_THAN', p, n - .5, links)
        both = math_node(nodes, 'MULTIPLY', lo, hi, links)
        inside = both if inside is None else math_node(nodes, 'MULTIPLY', inside, both, links)
        clamped = math_node(nodes, 'MINIMUM', math_node(nodes, 'MAXIMUM', p, 0.0, links), n - 1.0, links)
        idx.append((clamped, math_node(nodes, 'ROUND', clamped, links=links)))
    (_, ix), (_, iy), (kf, k_near) = idx
    # The CT blends the two nearest slices (thick slices read smoothly); labels use the nearest.
    k0 = math_node(nodes, 'FLOOR', kf, links=links)
    k1 = math_node(nodes, 'MINIMUM', math_node(nodes, 'ADD', k0, 1.0, links), Z - 1.0, links)
    frac = math_node(nodes, 'SUBTRACT', kf, k0, links)

    def atlas_uv(k):
        col = math_node(nodes, 'FLOORED_MODULO', k, float(C), links)
        row = math_node(nodes, 'FLOOR', math_node(nodes, 'DIVIDE', k, float(C), links), links=links)
        u = math_node(nodes, 'DIVIDE', math_node(nodes, 'ADD', math_node(nodes, 'ADD', math_node(
            nodes, 'MULTIPLY', col, float(X), links), ix, links), .5, links), float(C * X), links)
        v = math_node(nodes, 'DIVIDE', math_node(nodes, 'ADD', math_node(nodes, 'ADD', math_node(
            nodes, 'MULTIPLY', row, float(Y), links), iy, links), .5, links), float(R * Y), links)
        uv = nodes.new('ShaderNodeCombineXYZ')
        links.new(u, uv.inputs['X'])
        links.new(v, uv.inputs['Y'])
        return uv.outputs[0]
    texs = []
    for img, k in ((ct, k0), (lab, k_near), (ct, k1)):
        t = nodes.new('ShaderNodeTexImage')
        t.image, t.interpolation, t.extension = img, 'Closest', 'CLIP'
        links.new(atlas_uv(k), t.inputs['Vector'])
        texs.append(t)
    near_code, far_code = (nodes.new('ShaderNodeSeparateColor') for _ in range(2))
    links.new(texs[0].outputs['Color'], near_code.inputs[0])
    links.new(texs[2].outputs['Color'], far_code.inputs[0])
    blend = nodes.new('ShaderNodeMix')
    blend.data_type = 'FLOAT'
    links.new(frac, blend.inputs['Factor'])
    links.new(near_code.outputs[0], blend.inputs[2])
    links.new(far_code.outputs[0], blend.inputs[3])

    class _Code:  # the blended byte stands in for the single-slice decode below
        outputs = [blend.outputs[0]]
    # Decode HU from the atlas byte, then window it and colour it by tissue.
    code = _Code
    hu = math_node(nodes, 'MULTIPLY_ADD', code.outputs[0], 2040.0, links)
    hu.node.inputs[2].default_value = -1024.0
    knobs = {}
    for prop in ('window', 'level', 'tissue_colour'):
        val = nodes.new('ShaderNodeValue')
        val.name = prop
        driver(mat.node_tree, f'nodes["{prop}"].outputs[0].default_value', controls, prop)
        knobs[prop] = val.outputs[0]
    low = math_node(nodes, 'SUBTRACT', knobs['level'], math_node(nodes, 'MULTIPLY', knobs['window'], .5, links), links)
    grey = math_node(nodes, 'DIVIDE', math_node(nodes, 'SUBTRACT', hu, low, links), knobs['window'], links)
    grey.node.use_clamp = True
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'CONSTANT'
    links.new(code.outputs[0], ramp.inputs['Fac'])
    els = ramp.color_ramp.elements  # starts with two elements, at 0 and 1
    for i, (h, rgb) in enumerate(TISSUES):
        pos = max(0.0, (h + 1024) / 2040)
        if i < 2:
            e = els[i]
            e.position = pos
        else:
            e = els.new(pos)  # positions rise, so each new element lands last
        e.color = (*rgb, 1)
    shade = math_node(nodes, 'MULTIPLY_ADD', grey, .8, links)
    shade.node.inputs[2].default_value = .45
    textured = nodes.new('ShaderNodeMix')
    textured.data_type, textured.blend_type = 'RGBA', 'MULTIPLY'
    textured.inputs['Factor'].default_value = 1
    links.new(ramp.outputs['Color'], textured.inputs[6])
    links.new(shade, textured.inputs[7])
    base = nodes.new('ShaderNodeMix')
    base.data_type = 'RGBA'
    links.new(knobs['tissue_colour'], base.inputs['Factor'])
    links.new(grey, base.inputs[6])
    links.new(textured.outputs[2], base.inputs[7])
    tint = nodes.new('ShaderNodeValue')
    tint.name = 'label tint'
    driver(mat.node_tree, 'nodes["label tint"].outputs[0].default_value', controls, 'label_tint')
    alpha = texs[1].outputs['Alpha']
    segmented = math_node(nodes, 'GREATER_THAN', alpha, .75, links)
    inside = math_node(nodes, 'MULTIPLY', inside, math_node(nodes, 'GREATER_THAN', alpha, .25, links), links)
    amount = math_node(nodes, 'MULTIPLY', segmented, tint.outputs[0], links)
    blend = nodes.new('ShaderNodeMix')
    blend.data_type = 'RGBA'
    blend.blend_type = 'MULTIPLY'
    links.new(amount, blend.inputs['Factor'])
    links.new(base.outputs[2], blend.inputs[6])
    links.new(texs[1].outputs['Color'], blend.inputs[7])
    # Multiply keeps CT texture visible inside the tint; lift the colour so tints stay bright.
    lift = nodes.new('ShaderNodeMix')
    lift.data_type = 'RGBA'
    lift.blend_type = 'MIX'
    links.new(math_node(nodes, 'MULTIPLY', amount, .5, links), lift.inputs['Factor'])
    links.new(blend.outputs[2], lift.inputs[6])
    links.new(texs[1].outputs['Color'], lift.inputs[7])
    emit = nodes.new('ShaderNodeEmission')
    links.new(lift.outputs[2], emit.inputs['Color'])
    clear = nodes.new('ShaderNodeBsdfTransparent')
    mix = nodes.new('ShaderNodeMixShader')
    shown = nodes.new('ShaderNodeValue')
    shown.name = 'plane opacity'
    driver(mat.node_tree, 'nodes["plane opacity"].outputs[0].default_value', controls, 'plane_opacity')
    inside = math_node(nodes, 'MULTIPLY', inside, shown.outputs[0], links)
    links.new(math_node(nodes, 'SUBTRACT', 1.0, inside, links), mix.inputs['Fac'])
    links.new(emit.outputs['Emission'], mix.inputs[1])
    links.new(clear.outputs['BSDF'], mix.inputs[2])
    links.new(mix.outputs['Shader'], nodes['Material Output'].inputs['Surface'])
    return mat


def make_planes(group_coll):
    lo, hi = volume_bounds()
    centre = (lo + hi) / 2
    half = (hi - lo) / 2 * 1.002
    planes = []
    for name, axis in PLANES:
        # Local X/Y span the two other world axes; local Z is the world axis the plane slides on.
        if axis == 2:
            ex, ey, rot = half[0], half[1], (0, 0, 0)
        elif axis == 1:
            ex, ey, rot = half[0], half[2], (-math.pi / 2, 0, 0)
        else:
            ex, ey, rot = half[2], half[1], (0, math.pi / 2, 0)
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(-ex, -ey, 0), (ex, -ey, 0), (ex, ey, 0), (-ex, ey, 0)], [], [[0, 1, 2, 3]])
        obj = bpy.data.objects.new(name, mesh)
        obj.location = centre.tolist()
        obj.rotation_euler = rot
        obj.lock_location = [i != axis for i in range(3)]
        obj.lock_rotation = (True, True, True)
        obj.lock_scale = (True, True, True)
        limit = obj.constraints.new('LIMIT_LOCATION')
        for i, a in enumerate('xyz'):
            if i == axis:
                setattr(limit, f'use_min_{a}', True)
                setattr(limit, f'use_max_{a}', True)
                setattr(limit, f'min_{a}', float(lo[i]))
                setattr(limit, f'max_{a}', float(hi[i]))
        obj['cut'] = 0
        obj.id_properties_ui('cut').update(min=-1, max=1, description='1 removes the + side, -1 the - side, 0 none')
        obj.visible_shadow = False
        group_coll.objects.link(obj)
        planes.append(obj)
    return planes


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = f'Anatomy {CASE}'
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'MILLIMETERS'
    root = bpy.data.collections.new('Anatomy')
    scene.collection.children.link(root)
    groups = {}
    for g in pal.GROUPS:
        if any(pal.group(r['object']) == g for r in RECORDS):
            groups[g] = bpy.data.collections.new(g)
            root.children.link(groups[g])
    tools = bpy.data.collections.new('Section planes and scan')
    studio = bpy.data.collections.new('Studio')
    scene.collection.children.link(tools)
    scene.collection.children.link(studio)
    controls = bpy.data.objects.new('Controls', None)
    for prop, value, lo, hi, desc in (
            ('tissue_colour', .75, 0, 1, 'Colour the CT on the planes by tissue (fat, soft tissue, contrast, bone, '
                                         'lung, air) so wall and layer thickness reads directly'),
            ('window', 450., 50, 2500, 'CT window width (HU) on the planes'),
            ('level', 40., -1000, 1000, 'CT window centre (HU) on the planes'),
            ('label_tint', .3, 0, 1, 'Segment colour on the section planes'),
            ('skin_opacity', .12, 0, 1, 'Opacity of the body surface'),
            ('organ_opacity', 1., 0, 1, 'Opacity of organs and other structures'),
            ('plane_opacity', 1., 0, 1, 'Opacity of the CT on the section planes')):
        controls[prop] = value
        controls.id_properties_ui(prop).update(min=lo, max=hi, soft_min=lo, soft_max=hi, description=desc)
    tools.objects.link(controls)
    holder = bpy.data.objects.new('Scan frame', None)
    holder.empty_display_type = 'ARROWS'
    holder.matrix_world = Matrix((RAS * [[.001], [.001], [.001], [1]]).tolist())
    holder['xyz_to_ras_mm'] = json.dumps(frame['xyz_to_ras'])
    holder['shape_zyx'] = frame['shape_zyx']
    tools.objects.link(holder)
    planes = make_planes(tools)
    cut = cut_group(planes)
    layer = bpy.context.view_layer
    raw_coll = bpy.data.collections.new(RAW)
    scene.collection.children.link(raw_coll)

    def load(path, coll_layer, title):
        layer.active_layer_collection = coll_layer
        before = set(bpy.data.objects)
        res = bpy.ops.wm.obj_import(filepath=str(run / '04-meshes' / path), global_scale=.001,
                                    forward_axis='Y', up_axis='Z', validate_meshes=False)
        require(res == {'FINISHED'}, f'import {path}')
        obj, = set(bpy.data.objects) - before
        obj.name = obj.data.name = title
        obj.data.materials.clear()
        return obj
    for rec in RECORDS:
        name = rec['object']
        mat = structure_material(name, pal.colour(name), cut, controls)
        raw = load(rec['file'], layer.layer_collection.children[RAW], pal.pretty(name) + ' (raw voxels)')
        raw.data.materials.append(mat)
        raw['sha256'] = rec['sha256']
        obj = load(rec['smooth_file'], layer.layer_collection.children['Anatomy'].children[pal.group(name)],
                   pal.pretty(name))
        obj.data.materials.append(mat)
        obj.data.polygons.foreach_set('use_smooth', np.ones(len(obj.data.polygons), bool))
        obj['structure'] = name
        obj['surface'] = f'smoothed display surface ({SMOOTH}); raw voxel mesh in "{RAW}"'
        obj['sha256'] = rec['sha256']
        obj['review'] = 'pending'
        for k, v in rec['flags'].items():
            obj['flag_' + k] = v
        if name == 'body':
            obj.hide_select = True
            obj.visible_shadow = False
    layer.layer_collection.children[RAW].exclude = True  # kept in the file, out of the view
    ct = atlas_image('CT slices', np.load(run / '05-atlas' / 'ct.npy'), 'Non-Color')
    lab = atlas_image('Segment slices', np.load(run / '05-atlas' / 'labels.npy'), 'Non-Color')
    section = section_material(holder, ct, lab, controls)
    for plane in planes:
        plane.data.materials.append(section)
    axial = planes[2]
    axial['cut'] = 1  # opens on a cutaway: everything above the axial plane removed
    for plane in planes[:2]:
        plane.hide_set(True)
    studio_setup(scene, studio)
    scene['source'] = SOURCE.get(CASE, CASE)
    scene['not_found'] = ', '.join(segs['not_found']) or 'none'
    scene['failed'] = ', '.join(sorted({**meshes['failed'], **interior['failed']})) or 'none'
    scene['note'] = ('Shapes are automatic estimates from segmentation, provisional and unreviewed. '
                     'Recreational use only; not for diagnosis.')
    text = bpy.data.texts.new('READ ME')
    text.write(__doc__ + '\nSource: ' + scene['source'] + '\nNot found by the model: ' + scene['not_found']
               + '\nCould not be meshed: ' + scene['failed'] + '\n' + scene['note'] + '\n')
    out.mkdir()
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'Anatomy-{CASE}.blend'), compress=True)


def studio_setup(scene, coll):
    scene.cycles.transparent_max_bounces = 128  # stacked see-through layers stay clear when rendered
    lo, hi = volume_bounds()
    centre = Vector(((lo + hi) / 2).tolist())
    span = hi - lo

    def camera(name, direction, scale):
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        cam.data.type = 'ORTHO'
        cam.data.ortho_scale = scale
        cam.data.clip_end = 20
        cam.location = centre + Vector(direction).normalized() * 2.5
        cam.rotation_euler = (centre - cam.location).to_track_quat('-Z', 'Y').to_euler()
        coll.objects.link(cam)
        return cam
    scene.camera = camera('Front view', (0, 1, 0), 1.1 * max(span[0], span[2] * 4 / 3))
    camera('Three-quarter view', (-.55, .8, .45), 1.15 * max(span[0], span[2] * 4 / 3))
    for name, d, energy, size in (('Key', (-.4, .8, .6), 95, 1.0), ('Fill', (.8, .5, .1), 30, 1.2),
                                  ('Rim', (.2, -.9, .5), 90, .8)):
        lamp = bpy.data.objects.new(name, bpy.data.lights.new(name, 'AREA'))
        lamp.data.energy, lamp.data.size = energy, size
        lamp.location = centre + Vector(d).normalized() * 1.6
        lamp.rotation_euler = (centre - lamp.location).to_track_quat('-Z', 'Y').to_euler()
        coll.objects.link(lamp)
    scene.world = bpy.data.worlds.new('Studio')
    scene.world.color = (.03, .035, .045)
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x, scene.render.resolution_y = 1600, 1200
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'  # keeps organ colour from washing out
    scene.view_settings.exposure = -.25
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                sp = area.spaces.active
                sp.shading.type = 'MATERIAL'
                sp.shading.use_scene_lights = True
                sp.shading.use_scene_world = True
                sp.clip_start, sp.clip_end = .001, 50
                sp.region_3d.view_perspective = 'CAMERA'


def verify():
    scene = bpy.context.scene
    report = dict(case=CASE, structures={}, checks={})
    worst = 0.0
    for rec in RECORDS:
        shown = scene.objects[pal.pretty(rec['object'])]
        require(shown.users_collection[0].name == pal.group(rec['object']), f"{shown.name} group")
        require(len(shown.data.polygons) == rec['smooth_faces'], f'{shown.name} display surface')
        obj = scene.objects[pal.pretty(rec['object']) + ' (raw voxels)']
        require(obj.users_collection[0].name == RAW, f'{obj.name} reference collection')
        me = obj.data
        v = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', v)
        m = np.array(obj.matrix_basis)  # no parent; excluded objects have no evaluated matrix_world
        w = (v.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]) * 1000
        f = np.empty(len(me.loops), np.int64)
        me.loops.foreach_get('vertex_index', f)
        require(len(f) == 3 * len(me.polygons), f'{obj.name} triangles')
        src_v, src_f = read_obj(run / '04-meshes' / rec['file'])
        require(len(w) == len(src_v) and len(me.polygons) == len(src_f), f'{obj.name} counts')
        if not np.allclose(w, src_v, rtol=0, atol=1e-3):
            a, b = np.lexsort(w.T[::-1]), np.lexsort(src_v.T[::-1])
            require(np.allclose(w[a], src_v[b], rtol=0, atol=1e-3), f'{obj.name} vertex positions')
            remap = np.empty(len(w), np.int64)
            remap[a] = b
            f = remap[f]
        worst = max(worst, float(np.abs(np.sort(w, 0) - np.sort(src_v, 0)).max()))
        require(np.array_equal(canonical(f.reshape(-1, 3)), canonical(src_f)), f'{obj.name} faces or winding')
        require(obj.data.materials[0].node_tree.nodes.get('Group').node_tree.name == 'Section cut', 'cut shader')
        report['structures'][rec['object']] = dict(group=pal.group(rec['object']), vertices=len(w),
                                                   faces=len(src_f), flags=rec['flags'])
    report['checks']['max_vertex_displacement_mm'] = worst  # raw reference meshes vs their OBJs
    require(worst < 1e-3, 'vertex displacement')
    g = bpy.data.node_groups['Section cut']
    require(len(g.animation_data.drivers) == 3, 'plane drivers')
    for name, axis in PLANES:
        p = scene.objects[name]
        require(sum(not x for x in p.lock_location) == 1 and not p.lock_location[axis], f'{name} axis lock')
        require(p.data.materials[0].name == 'Section CT', f'{name} material')
        require(len(p.data.materials[0].node_tree.animation_data.drivers) == 5, f'{name} display drivers')
    holder = scene.objects['Scan frame']
    require(np.allclose(np.array(holder.matrix_world), RAS * [[.001], [.001], [.001], [1]], atol=1e-9),
            'scan frame')
    for name in ('CT slices', 'Segment slices'):
        img = bpy.data.images[name]
        require(img.packed_file and tuple(img.size) == (atlas['cols'] * X, atlas['rows'] * Y), f'{name} atlas')
    report['checks'].update(not_found=scene['not_found'], failed=scene['failed'], objects=len(RECORDS),
                            interior_layers=len(interior['meshes']),
                            planes=[n for n, _ in PLANES])
    (out / 'verification').mkdir(exist_ok=True)
    (out / 'verification' / 'reopen.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')


def read_obj(path):
    v, f = [], []
    with path.open() as fh:
        for line in fh:
            if line[0] == 'v':
                v.append(line[2:].split())
            elif line[0] == 'f':
                f.append(line[2:].split())
    return np.array(v, float), np.array(f, np.int64) - 1


def canonical(f):
    """Rotate each triangle to start at its smallest index (keeps winding), then sort rows."""
    r = np.argmin(f, axis=1)
    rows = np.arange(len(f))[:, None]
    g = f[rows, (r[:, None] + np.arange(3)) % 3]
    return g[np.lexsort(g.T[::-1])]


def render():
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 48
    scene.cycles.transparent_max_bounces = 128  # many see-through layers stack (gas, ghosted skin)
    scene.render.resolution_x, scene.render.resolution_y = 1200, 900
    planes = [scene.objects[n] for n, _ in PLANES]
    controls = scene.objects['Controls']
    shots = (('assembled', 'Front view', [0, 0, 0], [], {}),
             ('cut_axial', 'Three-quarter view', [0, 0, 1], [2], {}),
             ('cut_coronal', 'Front view', [0, 1, 0], [1], {}),
             ('cut_sagittal', 'Three-quarter view', [-1, 0, 0], [0], {}),
             ('interior', 'Three-quarter view', [0, 0, 1], [2], dict(organ_opacity=.25, plane_opacity=.35)))
    for name, cam, cuts, shown, settings in shots:
        for key in ('organ_opacity', 'plane_opacity'):
            controls[key] = settings.get(key, 1.)
        controls.update_tag()
        for i, p in enumerate(planes):
            p['cut'] = cuts[i]
            p.hide_render = i not in shown
        scene.camera = scene.objects[cam]
        for p in planes:
            p.update_tag()
        scene.frame_set(scene.frame_current)  # re-evaluate the cut drivers
        scene.render.filepath = str(out / 'verification' / f'{name}.png')
        bpy.ops.render.render(write_still=True)


{'build': build, 'verify': verify, 'render': render}[mode]()
