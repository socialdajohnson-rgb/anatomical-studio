"""Capture the demo timeline frame by frame over the DevTools protocol (run inside capture.sh)."""
import asyncio, base64, json, sys
from pathlib import Path
import aiohttp

PAGE, TIMELINE, OUT, FPS = sys.argv[1], Path(sys.argv[2]).read_text(), Path(sys.argv[3]), float(sys.argv[4])
ONLY = [float(x) for x in sys.argv[5].split(',')] if len(sys.argv) > 5 and sys.argv[5] else None
EARLY = "window.__errs=[];addEventListener('error',e=>__errs.push(String(e.message)));"

async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with aiohttp.ClientSession() as http:
        for _ in range(100):
            try:
                targets = await (await http.get('http://127.0.0.1:9333/json')).json(); break
            except Exception:
                await asyncio.sleep(.1)
        page = next(t for t in targets if t['type'] == 'page')
        async with http.ws_connect(page['webSocketDebuggerUrl'], max_msg_size=0) as ws:
            n = 0
            async def call(method, **params):
                nonlocal n
                n += 1
                await ws.send_json(dict(id=n, method=method, params=params))
                while True:
                    msg = await ws.receive_json()
                    if msg.get('id') == n:
                        return msg
            async def ev(expr):
                r = await call('Runtime.evaluate', expression=expr, awaitPromise=True, returnByValue=True)
                if 'exceptionDetails' in r.get('result', {}):
                    raise RuntimeError(json.dumps(r['result']['exceptionDetails'])[:2000])
                return r['result']['result'].get('value')
            await call('Page.enable')
            await call('Emulation.setDeviceMetricsOverride', width=1600, height=900, deviceScaleFactor=1, mobile=False)
            await call('Page.addScriptToEvaluateOnNewDocument', source=EARLY)
            await call('Page.navigate', url=PAGE)
            await ev("new Promise(r=>{const t=setInterval(()=>{if(window.DASHBOARD_READY){clearInterval(t);r(true)}},50)})")
            info = await ev(TIMELINE)
            print('setup', json.dumps(info), flush=True)
            times = ONLY or [i / FPS for i in range(int(info['duration'] * FPS))]
            meta = []
            for i, t in enumerate(times):
                m = await ev(f'__frame({t})')
                await ev('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(1))))')
                shot = await call('Page.captureScreenshot', format='png')
                (OUT / f'f{i:04d}.png').write_bytes(base64.b64decode(shot['result']['data']))
                m['file'] = f'f{i:04d}.png'
                meta.append(m)
                if i % 50 == 0:
                    print('frame', i, 'of', len(times), flush=True)
            (OUT / 'frames.json').write_text(json.dumps(meta))
            print('errors', await ev('window.__errs'), flush=True)

asyncio.run(main())
