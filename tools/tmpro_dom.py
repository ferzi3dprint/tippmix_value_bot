"""Tippmixpro eseményoldal szerkezetének felderítése (belépés nélkül): hogyan lehet egy kimenetelt
linkből/szkriptből a szelvényre tenni. Csak olvas, fogadást nem tesz."""
import json, sys, asyncio, re
from playwright.async_api import async_playwright

URL = sys.argv[1]
async def main():
    out = {"url": URL, "requests": [], "storage": {}}
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1280, "height": 900}, locale="hu-HU")
        pg.on("request", lambda r: out["requests"].append(r.method + " " + r.url[:200]) if ("glastcoper" in r.url or "tippmixpro" in r.url) and not any(r.url.lower().endswith(x) for x in (".svg",".png",".jpg",".css",".woff2",".js")) else None)
        await pg.goto(URL, wait_until="networkidle", timeout=60000)
        await pg.wait_for_timeout(4000)
        for t in ("Összes elutasítása", "Bezárom"):
            try:
                await pg.get_by_text(t, exact=False).first.click(timeout=3000); await pg.wait_for_timeout(800)
            except Exception: pass
        await pg.screenshot(path="dom_before.png")
        out["title"] = await pg.title()
        # odds-gombok (a Playwright-lokátor a shadow DOM-on is átlát)
        fr = next((f for f in pg.frames if "sports2." in f.url), pg.main_frame)
        out["frames"] = [f.url[:160] for f in pg.frames]
        loc = fr.locator("text=/^\\s*\\d+,\\d{2}\\s*$/")
        n = await loc.count(); out["n_odds"] = n
        info = []
        for i in range(min(n, 6)):
            el = loc.nth(i)
            info.append(await el.evaluate("""e => { const chain=[]; let c=e; for(let k=0;k<7&&c;k++){ chain.push(c.tagName+' '+[...(c.attributes||[])].map(a=>a.name+'='+a.value.slice(0,70)).join(' ')); c=c.parentElement||(c.getRootNode()&&c.getRootNode().host);} return {text:e.innerText, chain}; }"""))
        out["odds_buttons"] = info
        # egy odds megnyomása → URL / storage / hálózat változása
        try:
            await loc.nth(0).click(timeout=5000); await pg.wait_for_timeout(3000)
            out["after_click_url"] = pg.url
            out["frame_url_after"] = fr.url
            out["frame_storage"] = await fr.evaluate("() => Object.fromEntries(Object.keys(localStorage).map(k=>[k, localStorage.getItem(k).slice(0,1500)]))")
            out["frame_session"] = await fr.evaluate("() => Object.fromEntries(Object.keys(sessionStorage).map(k=>[k, sessionStorage.getItem(k).slice(0,1500)]))")
            out["storage"] = await pg.evaluate("() => Object.fromEntries(Object.keys(localStorage).map(k=>[k, localStorage.getItem(k).slice(0,1500)]))")
            out["session"] = await pg.evaluate("() => Object.fromEntries(Object.keys(sessionStorage).map(k=>[k, sessionStorage.getItem(k).slice(0,1500)]))")
            out["cookies"] = [c["name"] for c in await pg.context.cookies()]
            await pg.screenshot(path="dom_after.png")
        except Exception as e:
            out["click_error"] = str(e)[:300]
        await b.close()
    json.dump(out, open("dom_report.json", "w"), ensure_ascii=False, indent=1)
asyncio.run(main())
