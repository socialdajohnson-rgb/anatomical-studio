import json
import os
import sys

import bpy

LANDMARKS = {
    "Left": ((-41.0, 7.0, 18.0), (12.0, 10.0, 8.0)),
    "Right": ((29.0, -11.0, 3.0), (6.0, 8.0, 10.0)),
    "Top": ((4.0, 19.0, 57.0), (8.0, 12.0, 14.0)),
}
# Outward-facing (counter-clockwise seen from outside) quads, 1-based OBJ indices.
FACES = ((1, 4, 3, 2), (5, 6, 7, 8), (1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8))
TOLERANCE_MM = 1e-3


def parse_output_dir():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) != 1:
        raise SystemExit("usage: blender --background --python phantom.py -- EMPTY_DIR")
    out_dir = os.path.abspath(argv[0])
    if not os.path.isdir(out_dir):
        raise SystemExit(f"output directory does not exist: {out_dir}")
    if os.listdir(out_dir):
        raise SystemExit(f"output directory is not empty: {out_dir}")
    return out_dir


def box_bounds(center, size):
    lo = tuple(c - s / 2.0 for c, s in zip(center, size))
    hi = tuple(c + s / 2.0 for c, s in zip(center, size))
    return lo, hi


def write_box_obj(path, name, center, size):
    (x0, y0, z0), (x1, y1, z1) = box_bounds(center, size)
    verts = ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))
    lines = ["# Synthetic calibration phantom landmark, units: mm, +X right, +Y forward, +Z up",
             f"o {name}"]
    lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in verts]
    lines += ["f " + " ".join(str(i) for i in face) for face in FACES]
    with open(path, "x", encoding="ascii", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


def main():
    out_dir = parse_output_dir()
    factory_scenes = list(bpy.data.scenes)
    scene = bpy.data.scenes.new("Phantom")
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    view_layer = scene.view_layers[0]

    for name, (center, size) in LANDMARKS.items():
        obj_path = os.path.join(out_dir, f"{name}.obj")
        write_box_obj(obj_path, name, center, size)
        with bpy.context.temp_override(scene=scene, view_layer=view_layer):
            result = bpy.ops.wm.obj_import(
                filepath=obj_path, forward_axis="Y", up_axis="Z", global_scale=0.001,
                use_split_objects=True, use_split_groups=False, validate_meshes=True)
        if result != {"FINISHED"}:
            raise RuntimeError(f"OBJ import failed for {name}: {result}")

    names = sorted(obj.name for obj in scene.objects)
    if names != sorted(LANDMARKS):
        raise RuntimeError(f"unexpected objects in phantom scene: {names}")

    for window in bpy.context.window_manager.windows:
        window.scene = scene
    for old in factory_scenes:
        bpy.data.scenes.remove(old, do_unlink=True)
    view_layer.update()

    measured = {}
    for name, (center, size) in LANDMARKS.items():
        obj = scene.objects[name]
        coords = [obj.matrix_world @ v.co for v in obj.data.vertices]
        if len(coords) != 8:
            raise RuntimeError(f"{name}: expected 8 vertices, found {len(coords)}")
        lo = [round(min(c[i] for c in coords) * 1000.0, 6) for i in range(3)]
        hi = [round(max(c[i] for c in coords) * 1000.0, 6) for i in range(3)]
        exp_lo, exp_hi = box_bounds(center, size)
        for got, want in zip(lo + hi, exp_lo + exp_hi):
            if abs(got - want) > TOLERANCE_MM:
                raise RuntimeError(f"{name}: measured {lo}/{hi} != expected {exp_lo}/{exp_hi}")
        measured[name] = {"min_mm": lo, "max_mm": hi}

    if bpy.context.scene != scene:
        raise RuntimeError("phantom scene is not the active scene")
    blend_path = os.path.join(out_dir, "phantom.blend")
    result = bpy.ops.wm.save_as_mainfile(filepath=blend_path, check_existing=False, copy=False)
    if result != {"FINISHED"}:
        raise RuntimeError(f"saving {blend_path} failed: {result}")

    with open(os.path.join(out_dir, "measured.json"), "x", encoding="utf-8") as handle:
        json.dump(measured, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"phantom: wrote {len(measured)} landmarks to {out_dir}")


if __name__ == "__main__":
    main()