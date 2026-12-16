# Demo animation

How `docs/media/anatomical-studio-demo.gif` is made from a viewer built from a public scan.

1. `timeline.js`: a keyframed timeline that sets the viewer's exact state for each moment
   (camera, opacity sliders, body-system sliders, section planes, hover) through its own controls.
2. `capture.sh VIEWER.html OUTDIR 12`: renders every frame in headless Chrome inside a network
   namespace (no network) and saves PNGs plus `frames.json` (overlay positions). Needs `PY` set to
   a Python with `aiohttp` (the app's runtime has it).
3. `post.py OUTDIR out/name`: post-production (title and end cards, step captions, live sidebar
   cards, cursor, dissolves) and encoding to GIF (10 fps, 720 px, stable palette) and WebP.
   `--preview t1,t2` writes stills instead.

Use public or fabricated scans only, and credit the data source in the animation.
