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
        pg.on("request", lambda r: out["requests"].append(r.method + " " + r.url[:200]) if any(k in r.url.lower() for k in ("slip", "szelveny", "bet", "selection", "outcome")) else None)
        await pg.goto(URL, wait_until="networkidle", timeout=60000)
        await pg.wait_for_timeout(4000)
        for t in ("Elfogad", "Összes elfogadása", "Rendben", "Accept"):
            try:
                await pg.get_by_role("button", name=re.compile(t, re.I)).first.click(timeout=1500); break
            except Exception: pass
        await pg.screenshot(path="dom_before.png", full_page=False)
        out["title"] = await pg.title()
        # oddsgombok: rövid szöveg, benne tizedes szám
        out["odds_buttons"] = await pg.evaluate("""() => {
          const els=[...document.querySelectorAll('button,[role=button],div,span')].filter(e=>/^\\s*\\d+[.,]\\d{2}\\s*$/.test(e.innerText||'') && e.children.length<4);
          return els.slice(0,25).map(e=>{const c=e.closest('button,[role=button],[data-testid],[data-id]')||e;
            return {tag:c.tagName, text:(c.innerText||'').replace(/\\s+/g,' ').slice(0,80), attrs:[...c.attributes].map(a=>a.name+'='+a.value.slice(0,80)),
                    parent:(c.parentElement&&c.parentElement.outerHTML||'').slice(0,400)};});
        }""")
        out["links_tabs"] = await pg.evaluate("() => [...document.querySelectorAll('a')].map(a=>a.getAttribute('href')).filter(h=>h&&h.includes('esemenyek')).slice(0,30)")
        # első odds-gomb megnyomása → mi változik (URL, localStorage, szelvény)
        try:
            btn = pg.locator("text=/^\\s*\\d+[.,]\\d{2}\\s*$/").first
            await btn.click(timeout=5000); await pg.wait_for_timeout(2500)
            out["after_click_url"] = pg.url
            out["storage"] = await pg.evaluate("() => Object.fromEntries(Object.keys(localStorage).map(k=>[k, localStorage.getItem(k).slice(0,600)]))")
            out["session"] = await pg.evaluate("() => Object.fromEntries(Object.keys(sessionStorage).map(k=>[k, sessionStorage.getItem(k).slice(0,600)]))")
            out["slip_html"] = await pg.evaluate("() => { const s=[...document.querySelectorAll('[class*=slip i],[class*=szelveny i],[data-testid*=slip i],[class*=betslip i]')]; return s.slice(0,3).map(e=>e.outerHTML.slice(0,2500)); }")
            await pg.screenshot(path="dom_after.png")
        except Exception as e:
            out["click_error"] = str(e)[:300]
        await b.close()
    json.dump(out, open("dom_report.json", "w"), ensure_ascii=False, indent=1)
asyncio.run(main())
