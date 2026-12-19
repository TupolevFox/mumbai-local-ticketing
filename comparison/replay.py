"""Pair every checkout through the real commuter UI. Only use on the comparison ports."""
import asyncio
import argparse
import re
import time
from datetime import datetime
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

BASES = [18100, 18200]
DASH = "http://127.0.0.1:13100/d/rail-compare/mumbai-local"
opts = argparse.ArgumentParser()
opts.add_argument("--headless", action="store_true")
opts.add_argument("--output", type=Path, default=Path("results"))
args = opts.parse_args()
args.output.mkdir(exist_ok=True)


async def settings(client, case):
    for base in BASES:
        for port, path, body in [(base+5, 'mode', {'mode':case if case in ('limbo','slow','down') else 'ok'}),
                                 (base+4, 'degrade', {'failure_rate':int(case=='notice'),'delay_seconds':0})]:
            r = await client.post(f'http://127.0.0.1:{port}/admin/{path}',json=body)
            r.raise_for_status()


async def book(page, seat):
    await page.get_by_placeholder("Find seat",exact=False).fill(seat)
    await page.get_by_title("Select "+seat,exact=True).click()
    await page.locator("#commuter-email").fill("demo@example.com")
    async with page.expect_response(lambda r:r.url.endswith("/bookings") and r.request.method=="POST") as resp:
        await page.get_by_role("button",name="Hold Seats").click()
    b = await (await resp.value).json()
    await page.get_by_text("Seats held for "+seat,exact=False).first.wait_for()
    return b


async def pay(page,b,case):
    if case=="limbo":
        expiry = datetime.fromisoformat(b['holdExpiresAt'].replace('Z','+00:00')).timestamp()
        await asyncio.sleep(max(0,expiry-time.time()-1.9))
    async with page.expect_response(lambda r:r.url.endswith('/pay') and r.request.method=="POST") as resp:
        await page.get_by_role("button",name=re.compile("^Pay ₹")).click()
    r = await resp.value
    data = await r.json()
    outcome = data.get("code",data.get("status"))
    print(case,page.url,b["bookingId"],r.status,outcome,flush=True)
    return (r.status,outcome)


async def available(client,base):
    r=await client.get(f'http://127.0.0.1:{base}/api/v1/events/1/seats')
    return {s['seatNo'] for s in r.raise_for_status().json() if s['status']=='AVAILABLE' and s['seatNo'].startswith('W')}


async def run(browser,client):
    start=int(time.time())-8
    ctx=await browser.new_context(viewport={"width":1500,"height":1240})
    dash=await ctx.new_page()
    await dash.goto(DASH+"?from=now-5m&to=now&refresh=5s&kiosk")
    await dash.get_by_text('Refund exposure',exact=True).first.wait_for()
    pages=[await ctx.new_page() for _ in BASES]
    for page,base in zip(pages,BASES):
        await page.goto(f'http://127.0.0.1:{base}')
    expected={'notice':(200,'CONFIRMED'),'down':(503,'PAYMENT_GATEWAY_UNAVAILABLE'),
              'slow':(503,'PAYMENT_GATEWAY_UNAVAILABLE'),'limbo':(409,'HOLD_EXPIRED')}
    for case in expected:
        seat=sorted(set.intersection(*await asyncio.gather(*(available(client,b) for b in BASES))))[0]
        await settings(client,case)
        await pages[0].bring_to_front()
        bookings=await asyncio.gather(*(book(p,seat) for p in pages))
        print(case,seat,'Pay with 2s left' if case=='limbo' else 'Pay now',flush=True)
        outcomes=await asyncio.gather(*(pay(p,b,case) for p,b in zip(pages,bookings)))
        if outcomes != [expected[case],(200,'CONFIRMED')]:
            raise RuntimeError(f"Unexpected {case} results {outcomes}")
        await asyncio.sleep(1)
        await settings(client,'ok')
        if case=='notice':
            for _ in range(15):
                counts=[]
                for base,b in zip(BASES,bookings):
                    response=await client.get(f"http://127.0.0.1:{base}/api/v1/notifications/{b['bookingId']}")
                    counts.append(len(response.raise_for_status().json()))
                if counts==[0,1]: break
                await asyncio.sleep(1)
            if counts!=[0,1]: raise RuntimeError(f"Notice records {counts}")
            print('Notification records after recovery',counts,flush=True)
            await pages[1].get_by_role("button",name="Refresh",exact=True).last.click()
        for i,p in enumerate(pages):
            await p.bring_to_front()
            await p.evaluate("window.scrollTo(0,0)")
            await asyncio.sleep(.8)
            await p.screenshot(path=args.output/f"{case}-{'after' if i else 'before'}.png",full_page=True)
        await dash.bring_to_front()
        await asyncio.sleep(6)
    url=f"{DASH}?from={start}000&to={int(time.time())}000&kiosk"
    await dash.goto(url)
    await dash.wait_for_timeout(4000)
    await dash.screenshot(path=args.output/'Comparison.png')
    print(url,flush=True)
    (args.output/'Run.url').write_text('[InternetShortcut]\nURL='+url+'\n')


async def main():
    async with async_playwright() as pw, httpx.AsyncClient(trust_env=False) as client:
        browser=await pw.chromium.launch(channel="chrome",headless=args.headless)
        try:
            await run(browser,client)
        finally:
            await settings(client,"ok")
            await browser.close()


if __name__=='__main__':
    asyncio.run(main())
