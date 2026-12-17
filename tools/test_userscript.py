"""A felhasználói szkript próbája belépés nélkül: a linkből a tipp a szelvényre kerül-e (fogadás nincs)."""
import asyncio, json, sys
from playwright.async_api import async_playwright
URL = sys.argv[1]
SHIM = """window.__ferziStore = window.__ferziStore || {};
const GM = {setValue:(k,v)=>{localStorage.setItem('__gm_'+k,v);return Promise.resolve()}, getValue:(k,d)=>Promise.resolve(localStorage.getItem('__gm_'+k) ?? d)};"""
async def main():
    us = open("tools/ferzi_szelveny.user.js", encoding="utf-8").read()
    out = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 1280, "height": 900}, locale="hu-HU")
        pg = await ctx.new_page()
        await pg.goto(URL, wait_until="networkidle", timeout=60000); await pg.wait_for_timeout(3000)
        for t in ("Összes elutasítása", "Bezárom"):
            try: await pg.get_by_text(t).first.click(timeout=3000)
            except Exception: pass
        fr = next(f for f in pg.frames if "sports2." in f.url)
        lab = await fr.locator("button.OddsButton").nth(4).get_attribute("data-ubt-label")
        title = await fr.locator("button.OddsButton").nth(4).get_attribute("title")
        out["target"] = [lab, title]
        # a két kerethez külön tároló van (más domain) – a teszthez a függőben lévő tippet mindkettőbe beírjuk
        pend = json.dumps({"oid": lab, "offer": "", "tet": "500", "min": 0, "ts": 0, "added": False})
        for f in (pg.main_frame, fr):
            await f.evaluate("p => localStorage.setItem('__gm_ferzi_pending', p.replace('\"ts\": 0', '\"ts\": ' + Date.now()))", pend)
        await fr.evaluate(SHIM + us)
        await pg.wait_for_timeout(5000)
        out["frame_state"] = await fr.evaluate("() => localStorage.getItem('__gm_ferzi_pending')")
        out["selected"] = await fr.evaluate(f"() => {{ const b=document.querySelector('button[data-ubt-label=\"{lab}\"]'); return b && b.className; }}")
        await pg.screenshot(path="us_after.png")
        out["inputs_main"] = await pg.evaluate("() => [...document.querySelectorAll('input')].filter(i=>i.offsetParent).map(i=>[i.name,i.id,i.className.slice(0,60),i.placeholder])")
        out["inputs_frame"] = await fr.evaluate("() => [...document.querySelectorAll('input')].filter(i=>i.offsetParent).map(i=>[i.name,i.id,i.className.slice(0,60),i.placeholder])")
        await b.close()
    json.dump(out, open("us_report.json", "w"), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False)[:2000])
asyncio.run(main())
