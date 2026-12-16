"""Post-production for the Anatomical Studio demo: captions, control cards, cursor, title and end cards.

Usage: post.py FRAMES_DIR OUT_BASENAME [--preview t1,t2,...]
Writes OUT_BASENAME.gif and OUT_BASENAME.webp (or preview PNGs with --preview).
"""
import json, math, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FR = Path(sys.argv[1]); OUT = Path(sys.argv[2])
PREVIEW = [float(x) for x in sys.argv[4].split(',')] if len(sys.argv) > 3 and sys.argv[3] == '--preview' else None
META = json.loads((FR / 'frames.json').read_text())
FPS = 12
W, H = 840, 600                      # output; the 1260x900 canvas region scaled by 2/3
SC = W / 1260
CARD_SC = 0.82
NOTO = '/usr/share/fonts/truetype/noto/'
OS = '/usr/share/fonts/truetype/open-sans/'
F = lambda name, size: ImageFont.truetype(name, size)
BOLD, REG, LIGHT = NOTO + 'NotoSans-Bold.ttf', NOTO + 'NotoSans-Regular.ttf', OS + 'OpenSans-Light.ttf'
ACCENT = (232, 184, 90)
SCENES = [(0.0, 3.0, None), (3.0, 7.0, 'Fade the skin'), (7.0, 12.6, 'Set the opacity of each body system'),
          (12.6, 19.6, 'Slice through the real CT'), (19.6, 23.8, 'With or without the CT image'),
          (23.8, 28.4, 'Cut in any direction'), (28.4, 31.6, 'Point at anything to name it'), (31.6, 35.0, None)]
STEPS = [s for s in SCENES if s[2]]

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2
def fade(t, a, b, d=0.35): return ease(clamp((t - a) / d)) * ease(clamp((b - t) / d))

def shadowed(size, radius, blur=14, offset=(0, 6), alpha=150):
    w, h = size
    pad = blur * 2
    sh = Image.new('L', (w + pad * 2, h + pad * 2), 0)
    ImageDraw.Draw(sh).rounded_rectangle((pad + offset[0], pad + offset[1], pad + w + offset[0], pad + h + offset[1]), radius, fill=alpha)
    return sh.filter(ImageFilter.GaussianBlur(blur)), pad

def paste_alpha(base, img, xy, opacity):
    if opacity <= 0.003: return
    img = img.convert('RGBA')
    if opacity < 1:
        a = img.getchannel('A').point(lambda v: int(v * opacity)); img.putalpha(a)
    base.alpha_composite(img, (int(xy[0]), int(xy[1])))

def cursor_img(scale=1.0, pressed=False):
    s = 2  # draw at 2x then downsample for smooth edges
    pts = [(0, 0), (0, 17), (4.2, 13.2), (7, 19.5), (9.6, 18.4), (6.9, 12.3), (12.3, 12.3)]
    pts = [(x * s * 1.15 * scale + 4, y * s * 1.15 * scale + 4) for x, y in pts]
    im = Image.new('RGBA', (64, 64), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    sh = Image.new('RGBA', (64, 64), (0, 0, 0, 0)); ImageDraw.Draw(sh).polygon([(x + 2, y + 3) for x, y in pts], fill=(0, 0, 0, 110))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(2)))
    d.polygon(pts, fill=(255, 255, 255, 255) if not pressed else (255, 236, 200, 255), outline=(20, 20, 20, 255), width=2)
    return im.resize((32, 32), Image.LANCZOS)

CUR, CUR_DOWN = cursor_img(), cursor_img(pressed=True)

def text_w(draw, s, font): return draw.textlength(s, font=font)

def caption(base, t):
    for i, (a, b, c) in enumerate(SCENES):
        if c and a <= t < b + 0.0:
            op = fade(t, a, b)
            if op <= 0: return
            layer = Image.new('RGBA', base.size, (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
            n = [s[2] for s in STEPS].index(c) + 1
            fb, fs = F(BOLD, 25), F(BOLD, 13)
            slide = (1 - ease(clamp((t - a) / 0.45))) * -14
            x, y = 28 + slide, 26
            pill = f'{n} / {len(STEPS)}'
            pw = text_w(d, pill, fs) + 18
            d.rounded_rectangle((x, y + 6, x + pw, y + 28), 11, fill=ACCENT + (255,))
            d.text((x + 9, y + 8), pill, font=fs, fill=(25, 22, 16, 255))
            tw = text_w(d, c, fb)
            # soft scrim behind the title for contrast
            scrim = Image.new('RGBA', base.size, (0, 0, 0, 0))
            ImageDraw.Draw(scrim).rounded_rectangle((x - 14, y - 8, x + pw + 14 + tw + 18, y + 44), 16, fill=(0, 0, 0, 120))
            paste_alpha(base, scrim.filter(ImageFilter.GaussianBlur(10)), (0, 0), op)
            d.text((x + pw + 12, y), c, font=fb, fill=(255, 255, 255, 255))
            paste_alpha(base, layer, (0, 0), op)
            return

def credit(base, t):
    d = ImageDraw.Draw(base)
    s = 'Public CT: TCIA CMB-LCA, one subject (CC BY 4.0)'
    f = F(REG, 11)
    op = 1 - fade(t, 31.8, 99, 0.5)
    d.text((W - text_w(d, s, f) - 14, H - 22), s, font=f, fill=(170, 170, 170, int(200 * op)))

def title_card(base, t):
    op = 1 - ease(clamp((t - 2.3) / 0.7))
    if op <= 0: return
    layer = Image.new('RGBA', base.size, (12, 13, 15, 0))
    v = Image.new('L', base.size, 0); ImageDraw.Draw(v).rectangle((0, 0, W, H), fill=175)
    layer.putalpha(v)
    d = ImageDraw.Draw(layer)
    rise = (1 - ease(clamp(t / 0.8))) * 12
    f1, f2, f3 = F(BOLD, 46), F(REG, 19), F(BOLD, 13)
    t1 = 'Anatomical Studio'; t2 = 'Turn a CT scan into an interactive 3D model'; t3 = 'ON YOUR OWN COMPUTER  ·  OFFLINE  ·  OPEN SOURCE'
    d.text(((W - text_w(d, t1, f1)) / 2, 222 + rise), t1, font=f1, fill=(255, 255, 255, 255))
    d.text(((W - text_w(d, t2, f2)) / 2, 284 + rise), t2, font=f2, fill=(225, 225, 225, 255))
    d.rectangle((W / 2 - 28, 328 + rise, W / 2 + 28, 331 + rise), fill=ACCENT + (255,))
    d.text(((W - text_w(d, t3, f3)) / 2, 346 + rise), t3, font=f3, fill=ACCENT + (255,))
    paste_alpha(base, layer, (0, 0), op)

def end_card(base, t):
    op = ease(clamp((t - 31.35) / 0.6))
    if op <= 0: return
    layer = Image.new('RGBA', base.size, (12, 13, 15, 0))
    v = Image.new('L', base.size, 0); ImageDraw.Draw(v).rectangle((0, 0, W, H), fill=190)
    layer.putalpha(v)
    d = ImageDraw.Draw(layer)
    f1, f2, f3, f4 = F(BOLD, 40), F(REG, 18), F(BOLD, 16), F(REG, 12)
    lines = [('Anatomical Studio', f1, (255, 255, 255), 186),
             ('Your scan stays on your computer. Free and open source.', f2, (225, 225, 225), 244),
             ('github.com/socialdajohnson-rgb/anatomical-studio', f3, ACCENT, 292),
             ('Ideas, feedback and contributions welcome.', f2, (225, 225, 225), 330)]
    for s, f, c, y in lines:
        d.text(((W - text_w(d, s, f)) / 2, y), s, font=f, fill=c + (255,))
    for i, s in enumerate(['For exploration and art only. Not a medical device; never use it for diagnosis.',
                           'Scan shown: public chest CT, TCIA CMB-LCA (CC BY 4.0), doi:10.7937/3cx3-s132.']):
        d.text(((W - text_w(d, s, f4)) / 2, 404 + i * 19), s, font=f4, fill=(165, 165, 165, 255))
    paste_alpha(base, layer, (0, 0), op)

class CursorState:
    def __init__(self): self.pos = None; self.card = None

def control_card(base, shot, m, cs, t):
    """Crop the live sidebar control, float it as a card, draw the cursor on it."""
    name = m.get('card')
    # card visibility: fade around scene changes
    if not name:
        cs.card = None; cs.pos = None; return
    x0, y0, x1, y1 = m['cardRect']
    x0, y0, x1, y1 = x0 - 4, y0 - 4, min(x1 + 4, 338), y1 + 4
    crop = shot.crop((int(x0), int(y0), int(x1), int(y1)))
    cw, ch = int(crop.width * CARD_SC), int(crop.height * CARD_SC)
    crop = crop.resize((cw, ch), Image.LANCZOS)
    head = 22
    card = Image.new('RGBA', (cw + 16, ch + 16 + head), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((0, 0, card.width - 1, card.height - 1), 12, fill=(24, 26, 30, 245), outline=(255, 255, 255, 40))
    cd.text((10, 5), 'IN THE SIDEBAR', font=F(BOLD, 10), fill=ACCENT + (255,))
    mask = Image.new('L', crop.size, 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), 7, fill=255)
    card.paste(crop, (8, 8 + head), mask)
    cx, cy = 22, H - card.height - 40
    # scene-local fade
    sc = next((a, b) for a, b, _ in SCENES if a <= t < b)
    op = fade(t, sc[0], sc[1], 0.3)
    sh, pad = shadowed(card.size, 12)
    shl = Image.new('RGBA', sh.size, (0, 0, 0, 0)); shl.putalpha(sh)
    paste_alpha(base, shl, (cx - pad, cy - pad), op)
    paste_alpha(base, card, (cx, cy), op)
    if m.get('cursorAt'):
        px, py = m['cursorAt']
        tx = cx + 8 + (px - x0) * CARD_SC
        ty = cy + 8 + head + (py - y0) * CARD_SC
        if cs.card != name or cs.pos is None: cs.pos = (tx, ty)
        else: cs.pos = (cs.pos[0] + (tx - cs.pos[0]) * 0.45, cs.pos[1] + (ty - cs.pos[1]) * 0.45)
        cs.card = name
        draw_cursor(base, cs.pos, m.get('click'), op)

def draw_cursor(base, pos, pressed, op):
    x, y = pos
    if pressed:
        ring = Image.new('RGBA', (60, 60), (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse((6, 6, 54, 54), outline=ACCENT + (230,), width=3)
        paste_alpha(base, ring, (x - 30, y - 30), op)
    paste_alpha(base, CUR_DOWN if pressed else CUR, (x - 4, y - 4), op)

def compose(m, cs):
    t = m['t']
    shot = Image.open(FR / m['file']).convert('RGB')
    cx0, cy0, cx1, cy1 = [int(v) for v in m['canvasRect']]
    base = shot.crop((cx0, cy0, cx1, cy1)).resize((W, H), Image.LANCZOS).convert('RGBA')
    credit(base, t)
    if m.get('canvasCursor'):
        px, py = m['canvasCursor']
        draw_cursor(base, ((px - cx0) * SC, (py - cy0) * SC), False, fade(t, 28.4, 31.6, 0.25))
    control_card(base, shot, m, cs, t)
    caption(base, t)
    title_card(base, t)
    end_card(base, t)
    return base.convert('RGB')

def main():
    cs = CursorState()
    if PREVIEW:
        for t in PREVIEW:
            m = min(META, key=lambda m: abs(m['t'] - t))
            compose(m, cs).save(f'{OUT}-{t:05.1f}.png')
        return
    frames = []
    for i, m in enumerate(META):
        frames.append(compose(m, cs))
    # dissolve across the switch from the cut view to the whole view under the end card
    last = max(i for i, m in enumerate(META) if m['t'] < 31.6)
    for i, m in enumerate(META):
        if 31.6 <= m['t'] < 32.1:
            frames[i] = Image.blend(frames[last], frames[i], ease(clamp((m['t'] - 31.6) / 0.5)))
    # hold the end card a little longer
    frames += [frames[-1]] * int(FPS * 1.2)
    # GIF: 10 fps, 760 px wide, one global palette with a fine dark-grey ramp (the background
    # gradient and caption shadows) plus median-cut colours from sampled frames: stable, no banding.
    import os
    gw = int(os.environ.get('GIF_W', 760)); gfps = float(os.environ.get('GIF_FPS', 10))
    gh = round(H * gw / W)
    pick = [frames[min(len(frames) - 1, round(k * FPS / gfps))] for k in range(int(len(frames) * gfps / FPS))]
    small = [f.resize((gw, gh), Image.LANCZOS) for f in pick]
    ramp_n = 44
    ramp = [tuple(round(a + (b - a) * k / (ramp_n - 1)) for a, b in zip((6, 7, 8), (46, 50, 58))) for k in range(ramp_n)]
    sample = Image.new('RGB', (gw, gh * 8))
    for k, i in enumerate(range(0, len(small), len(small) // 8)[:8]):
        sample.paste(small[i], (0, gh * k))
    pinned = [ACCENT, (255, 255, 255), (25, 22, 16), (225, 225, 225), (165, 165, 165), (170, 170, 170),
              (24, 26, 30), (232, 184, 90), (214, 166, 74), (196, 150, 70)]
    n_mc = 256 - ramp_n - len(pinned)
    mc = sample.quantize(colors=n_mc, method=Image.Quantize.MEDIANCUT).getpalette()[:3 * n_mc]
    import numpy as np
    from scipy.spatial import cKDTree
    colours = np.array([mc[i:i + 3] for i in range(0, len(mc), 3)] + ramp + pinned, dtype=np.float32)
    tree = cKDTree(colours)
    flat = [c for rgb in colours.astype(int).tolist() for c in rgb]
    def to_p(f):
        a = np.asarray(f, dtype=np.float32).reshape(-1, 3)
        _, idx = tree.query(a, k=1)
        im = Image.fromarray(idx.astype(np.uint8).reshape(gh, gw), 'P'); im.putpalette(flat)
        return im
    gif = [to_p(f) for f in small]
    gif[0].save(f'{OUT}.gif', save_all=True, append_images=gif[1:], duration=int(1000 / gfps), loop=0, optimize=True)
    frames[0].save(f'{OUT}.webp', save_all=True, append_images=frames[1:], duration=int(1000 / FPS), loop=0, quality=82, method=4)
    for ext in ('gif', 'webp'):
        print(ext, round(Path(f'{OUT}.{ext}').stat().st_size / 1e6, 1), 'MB', len(frames), 'frames')

main()
