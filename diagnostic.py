from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(locale="ro-RO")
    pg.on("requestfailed", lambda r: print("HiSky esuat", r.url[:110], r.failure))
    pg.on("response", lambda r: (r.status >= 400) and print("HiSky raspuns", r.status, r.url[:110]))
    for u in ["https://hisky.aero/destinatii?tour_type=roundtrip&Origin1=RMO",
              "https://hisky.aero/cele-mai-mici-preturi?tour_type=roundtrip&Origin1=RMO&Destination1=BGY"]:
        try:
            r = pg.goto(u, wait_until="domcontentloaded", timeout=60000); print("HiSky status", r.status, pg.url)
        except Exception as e: print("HiSky goto", str(e)[:200])
        for s in (5, 20):
            pg.wait_for_timeout(s * 1000)
            print("HiSky titlu", pg.title(), "| butoane", pg.locator("button").count(), "| linkuri", pg.locator("a").count())
            print("HiSky text", " ".join(pg.locator("body").inner_text().split())[:350])
        print("HiSky linkuri", pg.eval_on_selector_all("a", "x=>x.map(a=>a.getAttribute('href')).filter(h=>/estination/.test(h||'')).slice(0,5)"))
