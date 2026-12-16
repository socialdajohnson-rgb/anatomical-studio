"""Drive headless Chrome over the DevTools protocol; run through tools/check_dashboard.sh.

Usage: dashboard_check.py PAGE_URL TEST_JS. Prints the test result as JSON.
"""
import asyncio, json, sys, time
import aiohttp

PAGE, TEST = sys.argv[1], open(sys.argv[2]).read()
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
            res = await call('Runtime.evaluate', expression=TEST, awaitPromise=True, returnByValue=True)
            out = res.get('result', {}).get('result', {}).get('value') or res
            if isinstance(out, dict):
                out['wallLoadSeconds'] = round(ready, 2)
            print(json.dumps(out, indent=1))

asyncio.run(main())
