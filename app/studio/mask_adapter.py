"""Segmentation masks -> per-component closed meshes via label_surface.surface (AS-629).

Input
    parts: non-empty dict {label: (mask, affine)}.
      label   non-empty str, used unchanged as the output key.
      mask    3D numpy array in Z,Y,X order, dtype bool or uint8 holding only 0/1.
      affine  4x4 voxel-centre XYZ (column, row, slice) -> RAS mm, last row exactly
              [0, 0, 0, 1], finite, condition number of the 3x3 part <= 1e6.
    All masks share one shape; all affines agree within 1e-5 absolute.
    surface: label_surface.surface(mask_zyx_bool, xyz_to_lps) -> (vertices_ras, faces).

Output
    {label: [(vertices, faces), ...]} with one pair per 6-connected component, in
    C-order raster scan order of each component's first voxel (Z slowest, X fastest).
    Vertices are RAS mm exactly as returned by surface(); faces are zero-based with
    positive signed volume. No smoothing, merging, capping or island removal.

Assumptions and limits
    * RAS -> LPS happens exactly once, here: diag(-1, -1, 1) applied to the composed
      crop affine. surface() converts back to RAS; its output is never reflected again.
    * Each component is cropped to its bounding box plus one background voxel per side;
      the crop offset is composed into the affine (A @ translate(offset_xyz)) before
      the LPS conversion, so physical placement equals the uncropped placement.
    * Foreground may not touch the original grid boundary (that would make the crop
      pad fall outside the grid and the surface open). Such masks are rejected.
    * Labels are independent and may overlap; each label sees only its own mask.
    * Unsupported topology fails explicitly: surface() decides what it can mesh, and any
      failure is re-raised with label/component context. When it reports more than one
      shell and the component encloses background (6-connected, binary_fill_holes), the
      error says 'cavity'. Nothing surface() accepts is rejected here; shapes with
      handles pass as long as surface() accepts them.
    * Practical bound: MAX_COMPONENTS per label (default 2000). Each component becomes
      a separate Blender object and a separate surface() call (pure-Python manifold
      checks), so more pieces usually signals a noisy segmentation, not anatomy.
      Exceeding it raises ValueError('fragmentation') instead of dropping islands.
    * Memory: one bool view and one int32 label volume per label, processed
      sequentially; per-component work touches only the padded crop.
    * All inputs are validated before any meshing, and the result is returned only
      if every component of every label succeeds (no partial success). Inputs are
      never mutated.

Exporter contract (for connecting to label_surface.export / Blender import)
    * Vertices are RAS millimetres; export() writes them unchanged as OBJ 'v' lines and
      writes faces 1-based. Blender import in the existing path uses global_scale=0.001,
      forward_axis='Y', up_axis='Z', so RAS X/Y/Z map to Blender X/Y/Z in metres.
    * Name objects f'{label}_{i}' with i starting at 1 in list order; that ordering is
      deterministic for identical inputs.
"""
import numpy as np
from scipy import ndimage

AFFINE_TOL = 1e-5
MAX_COMPONENTS = 2000
_RAS_TO_LPS = np.diag([-1.0, -1.0, 1.0, 1.0])
_SIX = ndimage.generate_binary_structure(3, 1)


def _validated(parts):
    if not isinstance(parts, dict) or not parts:
        raise ValueError('parts: expected non-empty dict')
    shape = ref = None
    checked = []
    for label, value in parts.items():
        if not isinstance(label, str) or not label:
            raise ValueError(f'label {label!r}: expected non-empty str')
        try:
            mask, affine = value
        except (TypeError, ValueError):
            raise ValueError(f'{label}: expected (mask, affine)') from None
        if not isinstance(mask, np.ndarray) or mask.ndim != 3:
            raise ValueError(f'{label}: mask must be a 3D numpy array')
        if mask.dtype == np.uint8:
            if np.any(mask > 1):
                raise ValueError(f'{label}: uint8 mask must contain only 0 and 1')
        elif mask.dtype != np.bool_:
            raise ValueError(f'{label}: mask dtype {mask.dtype} not bool or uint8')
        if min(mask.shape) < 3:
            raise ValueError(f'{label}: grid too small {mask.shape}')
        a = np.array(affine, dtype=float)  # copy; caller's affine untouched
        if (a.shape != (4, 4) or not np.isfinite(a).all()
                or not np.array_equal(a[3], [0, 0, 0, 1])):
            raise ValueError(f'{label}: affine must be finite homogeneous 4x4')
        if np.linalg.det(a[:3, :3]) == 0 or np.linalg.cond(a[:3, :3]) > 1e6:
            raise ValueError(f'{label}: affine singular or ill-conditioned')
        if shape is None:
            shape, ref = mask.shape, a
        elif mask.shape != shape:
            raise ValueError(f'{label}: grid shape {mask.shape} != {shape}')
        elif not np.allclose(a, ref, rtol=0, atol=AFFINE_TOL):
            raise ValueError(f'{label}: affine differs from first label beyond {AFFINE_TOL}')
        if not mask.any():
            raise ValueError(f'{label}: empty mask')
        for axis in range(3):
            if mask.take([0, -1], axis=axis).any():
                raise ValueError(f'{label}: foreground touches grid boundary')
        checked.append((label, mask, a))
    return checked


def _component_affine(affine_ras, offset_zyx):
    shift = np.eye(4)
    shift[:3, 3] = offset_zyx[::-1]  # ZYX crop origin -> XYZ voxel offset
    return _RAS_TO_LPS @ (affine_ras @ shift)


def build(parts, surface):
    """Return {label: [(vertices_ras, faces), ...]} per 6-connected component."""
    checked = _validated(parts)
    result = {}
    for label, mask, affine in checked:
        fg = mask if mask.dtype == np.bool_ else mask.view(np.bool_)  # 0/1 verified
        labels, count = ndimage.label(fg, structure=_SIX)
        if count > MAX_COMPONENTS:
            raise ValueError(f'{label}: fragmentation, {count} components > {MAX_COMPONENTS}')
        meshes = []
        for index, box in enumerate(ndimage.find_objects(labels), 1):
            # Foreground never touches the grid edge, so the padded slice stays in bounds.
            padded = tuple(slice(s.start - 1, s.stop + 1) for s in box)
            crop = labels[padded] == index
            xyz_to_lps = _component_affine(affine, np.array([s.start for s in padded], float))
            try:
                vertices, faces = surface(crop, xyz_to_lps)
            except ValueError as exc:
                reason = str(exc)
                if reason == 'multiple_shells' and not np.array_equal(
                        ndimage.binary_fill_holes(crop, structure=_SIX), crop):
                    reason = 'cavity (multiple_shells)'
                raise ValueError(f'{label} component {index}: {reason}') from exc
            meshes.append((vertices, faces))
        del labels
        result[label] = meshes
    return result


def synthetic_check(surface):
    """Representative synthetic end-to-end check; raises AssertionError on failure.

    Rotated, anisotropic, descending-slice affine; one label with two disconnected
    boxes, a second label overlapping the first; plus a mismatched-grid rejection.
    Expected vertices are computed independently: marching-cubes vertices of a
    voxel box lie half a voxel outside each exposed face, mapped straight to RAS.
    """
    import itertools
    ras = np.array([[0, 1.25, 0, -23], [-.75, 0, 0, 16], [0, 0, -2, 31], [0, 0, 0, 1]])
    boxes = {'A_1': (2, 5, 2, 4, 2, 3), 'A_2': (9, 11, 5, 7, 4, 6), 'B_1': (4, 7, 3, 6, 3, 5)}
    shape = (9, 10, 14)  # Z, Y, X

    def solid(name):
        x, X, y, Y, z, Z = boxes[name]
        m = np.zeros(shape, bool)
        m[z:Z + 1, y:Y + 1, x:X + 1] = True
        return m

    def expected(name):
        x, X, y, Y, z, Z = boxes[name]
        grid = range(x, X + 1), range(y, Y + 1), range(z, Z + 1)
        out = set()
        for p in itertools.product(*grid):
            for axis, r in enumerate(grid):
                for sign in (-1, 1):
                    q = list(p)
                    if q[axis] + sign not in r:
                        q[axis] += sign * .5
                        w = ras[:3, :3] @ q + ras[:3, 3]
                        out.add(tuple(round(float(c), 4) for c in w))
        return out

    parts = {'A': ((solid('A_1') | solid('A_2')).astype(np.uint8), ras.copy()),
             'B': (solid('B_1'), ras.copy())}
    assert np.any(parts['A'][0] & parts['B'][0])
    before = {k: (m.copy(), a.copy()) for k, (m, a) in parts.items()}
    result = build(parts, surface)
    for k, (m, a) in before.items():
        assert np.array_equal(parts[k][0], m) and np.array_equal(parts[k][1], a)
    assert [len(result['A']), len(result['B'])] == [2, 1]
    for name, (v, f) in (('A_1', result['A'][0]), ('A_2', result['A'][1]), ('B_1', result['B'][0])):
        got = {tuple(round(float(c), 4) for c in p) for p in v}
        assert len(v) == len(got) == len(expected(name)) and got == expected(name), name
        assert f.min() == 0 and f.max() == len(v) - 1
    bad = np.zeros((shape[0], shape[1], shape[2] + 1), bool)
    bad[1:-1, 1:-1, 1:-1] = True
    try:
        build({'A': parts['A'], 'C': (bad, ras.copy())}, surface)
    except ValueError:
        return True
    raise AssertionError('mismatched grid accepted')
