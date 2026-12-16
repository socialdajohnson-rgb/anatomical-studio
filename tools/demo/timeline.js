// Keyframed demo timeline for the Anatomical Studio viewer. window.__frame(t) sets the viewer to its
// exact state at time t (seconds) through the real UI controls, renders, and reports what to overlay.
(() => {
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const ease = x => x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  const seg = (t, a, b) => ease(clamp((t - a) / (b - a)));
  const mix = (a, b, k) => a + (b - a) * k;
  const aside = document.querySelector('aside');
  const planesEls = [...document.querySelectorAll('#planes .plane')];
  const planeRange = a => planesEls[a].querySelector('input[type=range]');
  const planeChk = a => planesEls[a].querySelector('input[type=checkbox]');
  const gIdx = g => META.groups.indexOf(g);
  const gRange = g => document.querySelectorAll('#groups summary input[type=range]')[gIdx(g)];
  const gSummary = g => document.querySelectorAll('#groups summary')[gIdx(g)];
  const SK = 'Skeletal system', RE = 'Respiratory system';
  const fit = fitDist();
  const HUD = document.getElementById('hud').textContent;
  Object.assign(document.getElementById('tip').style, { fontSize: '19px', padding: '7px 11px', lineHeight: '1.35', maxWidth: '520px', whiteSpace: 'nowrap' });

  function setRange(el, v) {
    v = +(+v).toFixed(4);
    if (Math.abs(+el.value - v) > 1e-6) { el.value = v; el.dispatchEvent(new Event('input')); }
  }
  function planeShow(a, on) { const c = planeChk(a); if (c.checked !== on) c.click(); }
  function planeCut(a, v) { if (S.planes[a].cut !== v) planesEls[a].querySelector(`[data-cut="${v}"]`).click(); }
  function rectOf(...els) {
    const rs = els.map(e => e.getBoundingClientRect());
    const x0 = Math.min(...rs.map(r => r.left)), y0 = Math.min(...rs.map(r => r.top));
    const x1 = Math.max(...rs.map(r => r.right)), y1 = Math.max(...rs.map(r => r.bottom));
    return [x0, y0, x1, y1];
  }
  function thumb(el) {
    const r = el.getBoundingClientRect(), k = (+el.value - +el.min) / (+el.max - +el.min);
    return [r.left + 8 + k * (r.width - 16), r.top + r.height / 2];
  }
  function centre(el) { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }
  function show(el) { // scroll the sidebar so el sits in its upper half
    const r = el.getBoundingClientRect(), a = aside.getBoundingClientRect();
    aside.scrollTop += r.top - a.top - 120;
  }

  // Axis extents: the slider limits are the scan bounds.
  const ax = a => [+planeRange(a).min, +planeRange(a).max];
  const [zLo, zHi] = ax(2), [xLo, xHi] = ax(0);

  const SCENES = [
    [0.0, 3.0, null],
    [3.0, 7.0, 'Fade the skin'],
    [7.0, 12.6, 'Set the opacity of each body system'],
    [12.6, 19.6, 'Slice through the real CT'],
    [19.6, 23.8, 'With or without the CT image'],
    [23.8, 28.4, 'Cut in any direction'],
    [28.4, 31.6, 'Point at anything to name it'],
    [31.6, 35.0, null],
  ];
  window.__DURATION = 35.0;
  window.__SCENES = SCENES;

  // Hover targets for the naming scene, found once with the viewer's own picking.
  let hoverPts = null;
  function findHover() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    const PREF = ['heart', 'aorta', 'liver', 'sternum', 'lung_upper_lobe_right', 'lung_middle_lobe_right'];
    let face = null, surf = null, best = 1e9, bestS = 1e9;
    for (let y = h * 0.2; y < h * 0.8; y += 12) for (let x = w * 0.25; x < w * 0.75; x += 12) {
      const hit = pickAt(x, y); if (!hit) continue;
      const d = Math.hypot(x - w * 0.5, y - h * 0.45);
      const rank = hit.object !== undefined ? PREF.indexOf((objects[hit.object] || {}).name) : -1;
      if (rank >= 0 && rank * 1000 + d < bestS) { bestS = rank * 1000 + d; surf = [x, y]; }
      if (hit.object === undefined && hit.label !== undefined && (META.labels[hit.label] || {}).name === 'heart' && d < best) { best = d; face = [x, y]; }
    }
    hoverOn = true;
    return { surf, face };
  }

  window.__frame = function (t) {
    const out = { t, caption: null, step: 0, card: null, cursor: null, canvasCursor: null, tip: false };
    SCENES.forEach(([a, b, c], i) => { if (t >= a && t < b) { out.caption = c; out.step = i; } });
    // ---- defaults (everything is set absolutely each frame)
    let yaw = -0.95, pitch = 0.16, dist = 1.0, skin = 0.6, sk = 1, re = 1, alpha = 1;
    let axialShow = false, axialCut = 0, axialPos = zHi, sagShow = false, sagCut = 0, sagPos = (xLo + xHi) / 2;
    let tipAt = null;

    // 0-7: orbit in while the skin fades
    yaw = mix(-0.95, -0.25, seg(t, 0, 7.4));
    skin = mix(0.6, 0.1, seg(t, 3.4, 6.2));
    if (t >= 3.0 && t < 7.0) { out.card = 'skin'; out.cursor = 'skin'; }
    // 7-12.6: body systems
    if (t >= 7.0) {
      yaw = mix(-0.25, 0.0, seg(t, 7.0, 9.5)); pitch = mix(0.16, 0.08, seg(t, 7.0, 9.5));
      sk = mix(1, 0.1, seg(t, 7.5, 9.1)); re = mix(1, 0.12, seg(t, 9.7, 11.3));
      out.card = t < 12.6 ? 'groups' : out.card; out.cursor = t < 9.4 ? 'sk' : t < 12.6 ? 're' : null;
    }
    // 12.6-19.6: axial slice sweep
    if (t >= 12.6) {
      const k = seg(t, 12.6, 13.6);
      sk = mix(sk, 1, k); re = mix(re, 1, k);
      yaw = mix(0.0, -0.7, k); pitch = mix(0.08, 0.62, k); dist = mix(1.0, 0.95, k);
      axialShow = t >= 13.4; axialCut = t >= 13.4 ? 1 : 0;
      const top = zHi - 4, low = zLo + (zHi - zLo) * 0.3, rest = zLo + (zHi - zLo) * 0.62;
      axialPos = t < 17.0 ? mix(top, low, seg(t, 13.9, 17.0)) : mix(low, rest, seg(t, 17.0, 19.0));
      yaw = t > 13.6 ? mix(-0.7, -0.45, seg(t, 13.6, 23.8)) : yaw;
      out.card = 'axial'; out.cursor = t < 13.75 ? 'axialBtn' : 'axialRange';
      out.click = t >= 13.25 && t < 13.55;
    }
    // 19.6-23.8: plane opacity off and on
    if (t >= 19.6) {
      alpha = t < 22.0 ? mix(1, 0, seg(t, 20.0, 21.1)) : mix(0, 1, seg(t, 22.4, 23.4));
      out.card = 'alpha'; out.cursor = 'alpha'; out.click = false;
    }
    // 23.8-28.4: sagittal cut from the patient's left
    if (t >= 23.8) {
      axialShow = false; axialCut = 0; alpha = 1;
      yaw = mix(-0.95, -0.7, seg(t, 23.8, 31.6)); pitch = 0.24; dist = 0.95;
      sagShow = true; sagCut = -1;
      const mid = (xLo + xHi) / 2, start = xHi - 6;
      sagPos = mix(start, mid, seg(t, 24.4, 27.6));
      out.card = 'sag'; out.cursor = t < 24.4 ? 'sagBtn' : 'sagRange'; out.click = t >= 24.0 && t < 24.3;
    }
    // 28.4-31.6: hover to name: surface, then the cut face
    if (t >= 28.4) {
      out.card = null; out.cursor = null; out.click = false;
      sagPos = (xLo + xHi) / 2;
    }
    // 31.6-35: whole view, slow orbit, for the end card
    if (t >= 31.6) {
      sagShow = false; sagCut = 0; skin = mix(0.1, 0.35, seg(t, 31.6, 33));
      yaw = mix(-0.7, -0.35, seg(t, 31.6, 35)); pitch = mix(0.22, 0.2, seg(t, 31.6, 35)); dist = 1.0;
    }

    // ---- apply through the UI
    CAM.yaw = yaw; CAM.pitch = pitch; CAM.target = VIEW_CENTRE.slice(); CAM.dist = fit * dist;
    setRange(document.getElementById('skin'), skin);
    setRange(gRange(SK), sk); setRange(gRange(RE), re);
    setRange(document.getElementById('planeAlpha'), alpha);
    planeCut(2, axialCut); planeShow(2, axialShow); setRange(planeRange(2), Math.round(axialPos * 2) / 2);
    planeCut(0, sagCut); planeShow(0, sagShow); setRange(planeRange(0), Math.round(sagPos * 2) / 2);
    document.getElementById('tip').style.display = 'none';
    document.getElementById('hud').textContent = HUD;
    render(false);

    if (t >= 28.4 && t < 31.6) {
      if (!hoverPts) hoverPts = findHover();
      const p = t < 30.0 ? hoverPts.surf : hoverPts.face, q = t < 30.0 ? null : hoverPts.surf;
      if (p) {
        let pos = p;
        if (q && t < 30.4) pos = [mix(q[0], p[0], seg(t, 30.0, 30.4)), mix(q[1], p[1], seg(t, 30.0, 30.4))];
        const r = canvas.getBoundingClientRect();
        out.canvasCursor = [pos[0] + r.left, pos[1] + r.top];
        const settled = (t > 28.7 && t < 30.0) || t > 30.55;
        if (settled) { showTip(pickAt(pos[0], pos[1]), { clientX: pos[0] + r.left, clientY: pos[1] + r.top }); out.tip = true; }
      }
    }

    // ---- overlay geometry (page coordinates after scrolling the sidebar)
    const cards = {
      skin: () => { const d = document.getElementById('skin').closest('details'); show(d); return rectOf(d); },
      groups: () => { const s = gSummary(SK); show(s); return rectOf(gSummary(SK), gSummary(RE)); },
      axial: () => { show(planesEls[2]); return rectOf(planesEls[2]); },
      alpha: () => { const row = document.getElementById('planeAlpha').closest('.row'); show(planesEls[2]); return rectOf(row, row.nextElementSibling); },
      sag: () => { show(planesEls[0]); return rectOf(planesEls[0]); },
    };
    if (out.card) out.cardRect = cards[out.card]();
    const cursors = {
      skin: () => thumb(document.getElementById('skin')),
      sk: () => thumb(gRange(SK)), re: () => thumb(gRange(RE)),
      axialBtn: () => centre(planesEls[2].querySelector('[data-cut="1"]')),
      axialRange: () => thumb(planeRange(2)),
      alpha: () => thumb(document.getElementById('planeAlpha')),
      sagBtn: () => centre(planesEls[0].querySelector('[data-cut="-1"]')),
      sagRange: () => thumb(planeRange(0)),
    };
    if (out.cursor) out.cursorAt = cursors[out.cursor]();
    hoverOn = true; document.getElementById('hud').textContent = HUD;
    const cr = canvas.getBoundingClientRect();
    out.canvasRect = [cr.left, cr.top, cr.right, cr.bottom];
    return out;
  };
  return { duration: window.__DURATION, zLo, zHi, xLo, xHi, groups: META.groups };
})()
