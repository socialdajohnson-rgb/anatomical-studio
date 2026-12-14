"""Independent AS-002 check. Use only with reviewed, local synthetic scenes."""
import copy
import json
import math
import os
from collections import Counter
from pathlib import Path
import subprocess
import sys

BLENDER = "/home/alex/Applications/blender-5.3.0-linux-x64/blender"
# Independent face coordinates in the task's +X right, +Z up physical frame.
LIMITS = {
    "Left":  ((-47, 2, 14), (-35, 12, 22)),
    "Right": ((26, -15, -2), (32, -7, 8)),
    "Top":   ((0, 13, 50), (8, 25, 64)),
}
TOL_MM = 0.001
MARKER = "AS002_OBSERVED "


def require(test, message):
    if not test:
        raise ValueError(message)


def inspect_scene():
    import bpy
    scene = bpy.context.scene
    units = scene.unit_settings
    require(bpy.app.version[:2] == (5, 3), "Requires Blender 5.3")
    require(units.system == "METRIC" and units.scale_length == 1, "Expected metres")
    require(sorted(o.name for o in scene.objects) == sorted(LIMITS), "Active scene objects")
    objects = {}
    deps = bpy.context.evaluated_depsgraph_get()
    for original in scene.objects:
        require(original.type == "MESH", original.name + " must be a mesh")
        obj = original.evaluated_get(deps)
        matrix = obj.matrix_world
        require(matrix.to_3x3().determinant() > 0, original.name + " reflected or singular")
        objects[obj.name] = {
            "vertices": [[float(x) * 1000 for x in matrix @ v.co] for v in obj.data.vertices],
            "faces": [list(p.vertices) for p in obj.data.polygons],
            "world_matrix_m": [list(row) for row in matrix],
        }
    print(MARKER + json.dumps(objects, allow_nan=False), flush=True)


def reopen(path):
    command = [BLENDER, "--background", "--factory-startup", "--disable-autoexec",
               "--offline-mode", "--threads", "1", str(path), "--python-exit-code", "1",
               "--python", str(Path(__file__).resolve()), "--", "inspect-scene"]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", timeout=90,
                            env={**os.environ, "CUDA_VISIBLE_DEVICES": ""})
    lines = [s[len(MARKER):] for s in result.stdout.splitlines() if s.startswith(MARKER)]
    require(result.returncode == 0 and len(lines) == 1,
            "Blender inspection failed. " + result.stdout[-1600:])
    return json.loads(lines[0])


def parse_obj(path):
    points, faces, names = [], [], []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        fields = line.partition("#")[0].split()
        if not fields:
            continue
        kind, *args = fields
        if kind == "o":
            names.append(" ".join(args))
        elif kind == "v":
            require(len(args) == 3, "Expected XYZ in " + path.name)
            points.append(list(map(float, args)))
        elif kind == "f":
            face = []
            for arg in args:
                idx = int(arg.split("/")[0])
                require(idx and abs(idx) <= len(points), "Invalid OBJ index")
                face.append(idx - 1 if idx > 0 else len(points) + idx)
            faces.append(face)
        elif kind not in ("g", "vn", "vt", "s"):
            raise ValueError("Unexpected OBJ entry " + kind)
    name = names[0] if names else path.stem
    require(len(names) <= 1 and name in LIMITS, "Unexpected object in " + path.name)
    return name, {"vertices": points, "faces": faces}


def vector(values, expected, label):
    require(isinstance(values, list) and len(values) == 3, label + " is not an XYZ vector")
    for axis, (x, y) in enumerate(zip(values, expected)):
        require(type(x) in (int, float) and math.isfinite(x) and abs(x - y) <= TOL_MM,
                f"{label} {'XYZ'[axis]} expected {y} mm, observed {x}")


def check_box(mesh, name, source):
    label = source + " " + name
    points = mesh["vertices"]
    require(len(points) == 8, label + " must have eight corners")
    lo, hi = LIMITS[name]
    # Match by nearest face, independent of rounding and vertex order.
    require(all(len(point) == 3 for point in points), label + " invalid point")
    corners = [tuple(min(ends, key=lambda v: abs(x - v)) for x, ends in zip(p, zip(lo, hi)))
               for p in points]
    require(len(set(corners)) == 8, label + " missing or duplicate corners")
    for point, corner in zip(points, corners):
        vector(point, corner, label + " corner")
    edges, planes = Counter(), Counter()
    for face in mesh["faces"]:
        require(len(face) in (3, 4) and len(set(face)) == len(face), label + " invalid face")
        plane = [(axis, corners[face[0]][axis]) for axis in range(3)
                 if len({corners[i][axis] for i in face}) == 1]
        require(len(plane) == 1, label + " nonplanar or interior face")
        planes[plane[0]] += len(face) - 2
        edges.update(zip(face, face[1:] + face[:1]))
    require(len(planes) == 6 and set(planes.values()) == {2}, label + " incomplete faces")
    require(all(n == 1 and edges[b, a] == 1 for (a, b), n in edges.items()),
            label + " open mesh or inconsistent winding")
    return {"min_mm": list(map(min, zip(*points))), "max_mm": list(map(max, zip(*points)))}


def validate(data):
    for key in ("measured.json", "OBJ", "Blender"):
        require(key in data, "Missing " + key)
        require(set(data[key]) == set(LIMITS), key + " landmark names")
    observed = {}
    for name, expected in LIMITS.items():
        raw = check_box(data["OBJ"][name], name, "OBJ")
        actual = check_box(data["Blender"][name], name, "Blender")
        measured = data["measured.json"][name]
        require(isinstance(measured, dict) and set(measured) == set(actual), name + " JSON keys")
        for key, target in zip(("min_mm", "max_mm"), expected):
            vector(actual[key], target, name + " bounds")
            vector(raw[key], actual[key], name + " transfer")
            vector(measured[key], target, name + " report")
            vector(measured[key], actual[key], name + " report vs scene")
        observed[name] = actual
    return observed


def controls(data):
    rejected = {}
    for fault in ("mirrored_positions", "wrong_scale", "missing_evidence"):
        trial = copy.deepcopy(data)
        if fault == "missing_evidence":
            del trial["measured.json"]
        else:
            for obj in trial["Blender"].values():
                for point in obj["vertices"]:
                    if fault == "mirrored_positions":
                        point[0] *= -1
                    else:
                        point[:] = [x * 1000 for x in point]
        try:
            validate(trial)
        except ValueError as exc:
            rejected[fault] = str(exc)
        else:
            raise ValueError("Unexpectedly accepted " + fault)
    return rejected


def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON field")
    return result


def run(folder):
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".obj")
    require(len(files) == 3, "Expected exactly three OBJ files")
    scene, report = folder / "phantom.blend", folder / "measured.json"
    for path in [*files, report, scene]:
        require(path.is_file() and not path.is_symlink(), "Missing or linked " + path.name)
    data = {"OBJ": dict(parse_obj(p) for p in files),
            "measured.json": json.loads(report.read_text(), object_pairs_hook=unique_fields),
            "Blender": reopen(scene)}
    bounds = validate(data)
    return {"status": "PASS", "tolerance_mm": TOL_MM, "bounds_mm": bounds,
            "world_matrices_m": {k: obj["world_matrix_m"] for k, obj in data["Blender"].items()},
            "in_memory_faults_rejected": controls(data)}


if __name__ == "__main__":
    if sys.argv[-2:] == ["--", "inspect-scene"]:
        inspect_scene()
    else:
        if len(sys.argv) != 2:
            sys.exit("Usage: python3 checks/run.py <run-folder>")
        try:
            print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2, allow_nan=False))
        except Exception as exc:
            print(json.dumps({"status": "FAIL", "error": str(exc)}), file=sys.stderr)
            sys.exit(1)
