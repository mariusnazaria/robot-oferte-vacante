"""Citește prețurile de pe site-uri. Fiecare funcție întoarce date simple, fără decizii."""
import re
import urllib.request
import urllib.robotparser
from datetime import date
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse

LUNI = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie",
        "august", "septembrie", "octombrie", "noiembrie", "decembrie"]
LUNI_SCURT = {"ian": 1, "feb": 2, "mar": 3, "apr": 4, "mai": 5, "iun": 6, "iul": 7, "aug": 8,
              "sep": 9, "sept": 9, "oct": 10, "noi": 11, "nov": 11, "dec": 12}
ZILE = ["lun", "mar", "mie", "joi", "vin", "sâm", "dum"]
ZBOR = "https://www.zbor.md/"
ZEBRA = "https://zebratur.md/oferte-fierbinti"
JOINUP = "https://joinup.md/ro"


def permis(url, agent="*"):
    """Respectă robots.txt. Dacă fișierul nu poate fi citit, continuă."""
    p = urlparse(url)
    rp = urllib.robotparser.RobotFileParser(f"{p.scheme}://{p.netloc}/robots.txt")
    try:
        with urllib.request.urlopen(rp.url, timeout=15) as r:
            rp.parse(r.read().decode("utf-8", "replace").splitlines())
    except Exception:
        return True
    return rp.can_fetch(agent, url)


def data_scurta(text, azi):
    """„19 ian. (mar)” -> dată, cu anul dedus și verificat după ziua săptămânii."""
    m = re.match(r"(\d{1,2}) ([a-zăâîșț]+)\.?\s*\((\S+)\)", text.strip().lower())
    if not m or m.group(2) not in LUNI_SCURT:
        return None
    for an in (azi.year, azi.year + 1):
        try:
            d = date(an, LUNI_SCURT[m.group(2)], int(m.group(1)))
        except ValueError:
            continue
        if d >= azi and ZILE[d.weekday()] == m.group(3).rstrip("."):
            return d
    return None


def zbor(page, cfg, azi):
    """Întoarce {ruta: {nume, link, zboruri: [{plecare, retur, pret, direct, companii}]}}"""
    page.goto(ZBOR, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector('a[href*="chi"]', state="attached", timeout=30000)
    hrefuri = page.eval_on_selector_all("a", "x => x.map(a => a.getAttribute('href') || '')")
    rute = sorted({unquote(h).rstrip("/").split("/")[-1] for h in hrefuri if re.search(r"orașe/chișinău-", unquote(h))})
    if not rute:
        raise RuntimeError("nu găsesc rutele")
    rez, erori = {}, []
    for ruta in rute:
        try:
            r = zbor_ruta(page, ruta, azi)
            if r["zboruri"]:
                rez[ruta.split("-", 1)[1]] = r
        except Exception as e:
            erori.append(f"{ruta}: {type(e).__name__}")
        page.wait_for_timeout(1000)
    if not rez:
        raise RuntimeError("nicio rută citită " + ", ".join(erori)[:200])
    return rez, erori


def zbor_ruta(page, ruta, azi):
    link = f"{ZBOR}{quote('orașe')}/{quote(ruta)}"
    page.goto(link, wait_until="domcontentloaded", timeout=45000)
    fila = page.locator("button[role=tab][id*=round-trip]").first
    fila.wait_for(state="attached", timeout=20000)
    for _ in range(10):  # fila răspunde abia după ce pagina e pornită complet
        fila.evaluate("e => e.dispatchEvent(new MouseEvent('mousedown', {bubbles: true, button: 0}))")
        page.wait_for_timeout(500)
        if fila.get_attribute("data-state") == "active":
            break
    page.wait_for_timeout(700)
    randuri = page.eval_on_selector_all("[role=tabpanel][id*=round-trip] li", """x => x.map(li => ({
        text: li.innerText, companii: [...new Set([...li.querySelectorAll('img[alt]')].map(i => i.alt))]}))""")
    zboruri = [z for z in (rand_zbor(r, azi) for r in randuri) if z]
    nume = re.search(r"[-–] (.+)", randuri[0]["text"].split("\n")[1]) if randuri else None
    return {"nume": nume.group(1).strip() if nume else ruta, "link": link, "zboruri": zboruri}


def rand_zbor(r, azi):
    linii = [x.strip() for x in r["text"].split("\n") if x.strip()]
    date_ = [d for d in (data_scurta(x, azi) for x in linii) if d]
    pret = re.search(r"(\d[\d\s.]*)\s*€", linii[-1].replace("\u00a0", " ")) if linii else None
    if len(date_) != 2 or not pret or date_[1] < date_[0]:
        return None
    return {"plecare": date_[0], "retur": date_[1], "pret": int(re.sub(r"\D", "", pret.group(1))),
            "direct": sum(x == "direct" for x in linii) == 2, "companii": r["companii"]}


def joinup(page, azi):
    """Hotelurile de pe prima pagină. Prețul e pe pachet, pentru doi adulți."""
    page.goto(JOINUP, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector('a[href*="/hotel/"]', state="attached", timeout=30000)
    page.wait_for_timeout(3000)
    carduri = page.eval_on_selector_all('a[href*="/hotel/"]', """x => x.map(a => ({href: a.getAttribute('href'),
        nume: (a.querySelector('h2 span') || {}).textContent || '', stele: (a.querySelector('[data-test-id=hotel-rating]') || {}).textContent || '',
        p: [...a.querySelectorAll('p')].map(e => e.textContent), poza: (a.querySelector('img') || {}).src || ''}))""")
    rez = {o["id"]: o for o in (oferta_joinup(c) for c in carduri) if o and o["plecare"] > azi}
    if not rez:
        raise RuntimeError("nicio ofertă citită")
    return list(rez.values())


def oferta_joinup(c):
    q = {k: v[0] for k, v in parse_qs(urlparse(c["href"]).query).items()}
    hotel = re.search(r"/hotel/(\d+)", c["href"])
    # „911 € / 273 €”: prețul întreg și avansul
    pret = re.match(r"\s*(\d[\d\s\u00a0]*)€", c["p"][-1]) if c["p"] else None
    if not (hotel and pret and q.get("date") and q.get("stay", "").isdigit()):
        return None
    loc = ", ".join(reversed([x.strip() for x in c["p"][0].split("•")])) if len(c["p"]) > 1 else ""
    stele = re.search(r"\d", c["stele"])
    return {"id": f"{hotel.group(1)}-{q['date']}-{q['stay']}", "nume": c["nume"].strip(), "stele": stele.group() if stele else "",
            "loc": loc or "Vacanță", "poza": c["poza"], "plecare": date.fromisoformat(q["date"]), "nopti": int(q["stay"]),
            "masa": "", "nou": int(re.sub(r"\D", "", pret.group(1))), "link": urljoin(JOINUP, c["href"])}


def bani(t):
    return int(t.replace(".", "").replace("\u00a0", "").replace(" ", ""))


def zebra(page):
    page.goto(ZEBRA, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector('a[href^="/oferta/"]', timeout=30000)
    carduri = page.evaluate("""() => {
        let tara = '';
        const rez = [];
        for (const e of document.querySelectorAll('h2, a[href^="/oferta/"]')) {
            if (e.tagName === 'H2') { tara = (e.innerText.match(/ în (.+)$/) || [])[1] || ''; continue; }
            rez.push({href: e.getAttribute('href'), text: e.innerText, tara: tara,
                nume: (e.querySelector('h3') || {}).innerText || '',
                stele: (e.querySelector('h3 [aria-label]') || e).getAttribute('aria-label') || '',
                poza: (e.querySelector('img') || {}).src || ''});
        }
        return rez;
    }""")
    oferte = {}
    for c in carduri:
        o = oferta_zebra(c)
        if o:
            oferte[o["id"]] = o
    if not oferte:
        raise RuntimeError("nicio ofertă citită")
    return list(oferte.values())


def locul(loc, tara):
    tara = tara.replace("Emiratele Arabe Unite", "Emirate")
    if tara and tara not in loc.split(", "):
        loc = f"{loc}, {tara}" if loc else tara
    return loc or "Vacanță"


def oferta_zebra(c):
    m = re.search(r"/oferta/([\w-]+)\?.*?plecare=(\d{4}-\d\d-\d\d)&nopti=(\d+)", c["href"])
    text = c["text"].replace("\u00a0", " ")
    preturi = [bani(p) for p in re.findall(r"(\d{1,3}(?:\.\d{3})+|\d+)\s*€", text)]
    if not m or len(preturi) < 2:
        return None
    vechi, nou = preturi[0], preturi[1]
    if not 0 < nou < vechi:
        return None
    masa = re.search(r"nop[țt]i\s*·\s*(UAI|AI|FB|HB|BB|RO)", text)
    linii = [x.strip() for x in text.split("\n") if x.strip()]
    i = next((i for i, x in enumerate(linii) if re.search(r"\d+ nop", x)), 0)
    loc = linii[i - 1] if i and "%" not in linii[i - 1] and linii[i - 1] != c["nume"].strip() else ""
    stele = re.search(r"\d", c.get("stele") or "")
    return {"id": m.group(1), "nume": c["nume"].strip().split("\n")[0], "stele": stele.group() if stele else "",
            "loc": locul(loc, c.get("tara", "")), "poza": c.get("poza", ""),
            "plecare": date.fromisoformat(m.group(2)),
            "nopti": int(m.group(3)), "masa": masa.group(1) if masa else "",
            "vechi": vechi, "nou": nou, "link": urljoin(ZEBRA, c["href"])}
