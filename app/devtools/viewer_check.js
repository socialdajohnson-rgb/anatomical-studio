(async () => {
  const out = { status: document.querySelector('#status').textContent, ready: !!window.DASHBOARD_READY };
  try {
    out.renderer = gl.getParameter(gl.RENDERER);
    const frame = () => { const a = performance.now(); render(false); gl.finish(); return performance.now() - a; };
    const med = a => a.sort((x, y) => x - y)[a.length >> 1];
    frame(); out.frameMs = +med([...Array(9)].map(() => { CAM.yaw += 0.2; return frame(); })).toFixed(1);
    let a = performance.now(); pickAt(canvas.clientWidth / 2, canvas.clientHeight / 2); out.pickMs = +(performance.now() - a).toFixed(1);
    out.objectsPerSystem = Object.fromEntries(META.groups.map(g => [g, objects.filter(o => o.group === g).length]));
    const drawn = () => objects.filter(o => shown(o) && alphaOf(o) > 0.004).length;
    out.drawnAtStart = drawn();
    const boxes = [...document.querySelectorAll('#groups summary input[type=checkbox]')];
    const ranges = [...document.querySelectorAll('#groups summary input[type=range]')];
    out.systemToggleOk = META.groups.every((g, i) => { boxes[i].click(); const off = drawn(); boxes[i].click();
      return off === out.drawnAtStart - objects.filter(o => o.group === g && alphaOf(o) > 0.004).length && drawn() === out.drawnAtStart; });
    ranges.forEach(r => { r.value = 0.4; r.dispatchEvent(new Event('input')); });
    out.systemOpacityOk = Object.values(groups).every(g => g.opacity === 0.4);
    ranges.forEach(r => { r.value = 1; r.dispatchEvent(new Event('input')); });
    const rowsEls = [...document.querySelectorAll('.obj')];
    out.structureRows = rowsEls.length;
    out.structureToggleOk = rowsEls.every((row, i) => { const c = row.querySelector('input[type=checkbox]'); c.click(); const ok = drawn() <= out.drawnAtStart && !objects[rows[i].o.index].visible; c.click(); return ok && objects[rows[i].o.index].visible; });
    out.structureOpacityOk = rowsEls.every((row, i) => { const r = row.querySelector('input[type=range]'); r.value = 0.3; r.dispatchEvent(new Event('input')); const ok = rows[i].o.opacity === 0.3; r.value = 1; r.dispatchEvent(new Event('input')); return ok; });
    document.querySelector('#hideAll').click(); out.drawnAfterHideAll = drawn();
    document.querySelector('#showAll').click(); out.drawnAfterShowAll = drawn();
    for (const id of ['organ', 'interior', 'skin', 'planeAlpha', 'tissue', 'window', 'level', 'tint']) { const el = document.getElementById(id); for (const v of [el.min, el.max]) { el.value = v; el.dispatchEvent(new Event('input')); } }
    S.organ = 0.3; S.planes.forEach(p => { p.show = true; p.cut = 1; });
    out.frameAllPlanesTranslucentMs = +med([...Array(5)].map(frame)).toFixed(1);
    a = performance.now(); const hit = pickAt(canvas.clientWidth / 2, canvas.clientHeight / 2); out.pickPlaneMs = +(performance.now() - a).toFixed(1);
    out.pickKind = hit ? (hit.object !== undefined ? 'structure' : 'cross-section') : 'nothing';
    out.glError = gl.getError();
  } catch (e) { out.testError = String(e && e.stack || e); }
  out.pageErrors = window.__errs;
  out.canvas = [canvas.width, canvas.height];
  return out;
})()
