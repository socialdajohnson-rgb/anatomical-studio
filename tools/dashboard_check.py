"""Drive headless Chrome over the DevTools protocol; run through tools/check_dashboard.sh.

Usage: dashboard_check.py PAGE_URL TEST_JS [SHOT_DIR]. Prints the test result as JSON.
With SHOT_DIR, first saves PNG views of the untouched page there (for visual review).
"""
import asyncio, base64, json, sys, time
from pathlib import Path
import aiohttp

PAGE, TEST = sys.argv[1], open(sys.argv[2]).read()
SHOTS = Path(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else None
# name, page set-up. Each starts from the page as opened, then changes only what it names.
VIEWS = (('open', ''),
         ('front', "document.querySelector('[data-view=front]').click()"),
         ('axial_cut', "document.querySelector('[data-view=three]').click(); const p=document.querySelectorAll('#planes .plane')[2];"
                       " const b=p.querySelector('input[type=checkbox]'); if(!b.checked) b.click(); p.querySelector('[data-cut=\"1\"]').click();"
                       " const o=document.getElementById('organ'); o.value=.55; o.dispatchEvent(new Event('input'))"),
         ('sagittal_cut', "document.querySelector('[data-view=left]').click(); const p=document.querySelectorAll('#planes .plane')[0];"
                          " const b=p.querySelector('input[type=checkbox]'); if(!b.checked) b.click(); p.querySelector('[data-cut=\"1\"]').click()"))
if len(sys.argv) > 4:  # optional JSON list of [name, set-up JS] pairs replaces the default views
    VIEWS = tuple(map(tuple, json.loads(Path(sys.argv[4]).read_text())))
EARLY = ("window.__errs=[];addEventListener('error',e=>__errs.push(String(e.message)));"
         "addEventListener('unhandledrejection',e=>__errs.push(String(e.reason)));")

async def main():
    async with aiohttp.ClientSession() as http:
        for _ in range(100):
            try:
                targets = await (await http.get('http://127.0.0.1:9333/json')).json()
                break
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
            await call('Page.enable')
            await call('Page.addScriptToEvaluateOnNewDocument', source=EARLY)
            t0 = time.monotonic()
            await call('Page.navigate', url=PAGE)
            wait = ("new Promise(r=>{const t=setInterval(()=>{if(window.DASHBOARD_READY||!/^(Unpacking|$)/.test("
                    "document.querySelector('#status').textContent)){clearInterval(t);r(true)}},50)})")
            await call('Runtime.evaluate', expression=wait, awaitPromise=True)
            ready = time.monotonic() - t0
            if SHOTS:
                SHOTS.mkdir(parents=True, exist_ok=True)
                for name, setup in VIEWS:
                    await call('Page.reload')
                    await call('Runtime.evaluate', expression=wait, awaitPromise=True)
                    await call('Runtime.evaluate', expression='(()=>{' + setup + '; render(false); return 1})()',
                               awaitPromise=True)
                    await asyncio.sleep(.3)
                    shot = await call('Page.captureScreenshot', format='png')
                    (SHOTS / f'{name}.png').write_bytes(base64.b64decode(shot['result']['data']))
                await call('Page.reload')
                await call('Runtime.evaluate', expression=wait, awaitPromise=True)
            res = await call('Runtime.evaluate', expression=TEST, awaitPromise=True, returnByValue=True)
            out = res.get('result', {}).get('result', {}).get('value') or res
            if isinstance(out, dict):
                out['wallLoadSeconds'] = round(ready, 2)
            print(json.dumps(out, indent=1))

asyncio.run(main())
