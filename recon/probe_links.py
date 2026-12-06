"""Felderítés: a klasszikus Tippmix (tippmix.hu) esemény-oldalainak URL-formátuma."""
import os, re, sys, asyncio
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import classicfeed as cf
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome")
        pg = await b.new_page(viewport={"width": 1300, "height": 900})
        for url in ["https://www.tippmix.hu/", "https://www.tippmix.hu/sportfogadas"]:
            try:
                await pg.goto(url, wait_until="networkidle", timeout=45000)
            except Exception as e:
                print("HIBA", url, e)
            await pg.wait_for_timeout(4000)
            hrefs = await pg.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
            print("OLDAL", url, "->", pg.url, len(hrefs))
            for h in sorted(set(hrefs)):
                if re.search(r"\d{5,}", h) or "esemeny" in h or "event" in h or "merkozes" in h:
                    print("  LINK", h)
        # kattintás egy eseményre
        try:
            el = pg.locator("text=/ - /").first
            await el.click(timeout=8000)
            await pg.wait_for_timeout(4000)
            print("KATTINTÁS UTÁN", pg.url)
        except Exception as e:
            print("KATT HIBA", str(e)[:200])
        await b.close()
asyncio.run(main())
