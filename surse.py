"""Citește prețurile de pe site-uri. Fiecare funcție întoarce date simple, fără decizii."""
import calendar
import re
import urllib.request
import urllib.robotparser
from datetime import date, timedelta
from urllib.parse import urljoin, urlparse

LUNI = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie",
        "august", "septembrie", "octombrie", "noiembrie", "decembrie"]
HISKY = "https://hisky.aero/"
ZEBRA = "https://zebratur.md/oferte-fierbinti"

# Secțiunea unei luni = cel mai mare element care conține un singur buton cu nume de lună.
JS_SECTIUNI = """
() => {
  const LUNA = /^(ianuarie|februarie|martie|aprilie|mai|iunie|iulie|august|septembrie|octombrie|noiembrie|decembrie) \\d{4}$/i;
  const ZI = /^\\d{1,2}(\\s*€\\s*[\\d.,]+)?$/;
  const text = e => (e.innerText || '').trim();
  const butoane = [...document.querySelectorAll('button')].filter(b => LUNA.test(text(b)));
  return butoane.map(b => {
    let s = b;
    while (s.parentElement && butoane.filter(x => s.parentElement.contains(x)).length === 1) s = s.parentElement;
    const zile = [...s.querySelectorAll('*')].filter(e => ZI.test(text(e)) && !ZI.test(text(e.parentElement)));
    return {luna: text(b), text: text(s), zile: zile.map(text)};
  });
}
"""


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


def luna_din_text(t):
    nume, an = t.lower().split()
    return int(an), LUNI.index(nume) + 1


def preturi_din_calendar(luna_text, zile):
    """Întoarce {data: preț}. None dacă grila nu corespunde lunii (pagină neactualizată)."""
    an, luna = luna_din_text(luna_text)
    numere = [int(re.match(r"\d+", z).group()) for z in zile]
    if 1 not in numere:
        return None
    start = numere.index(1)
    nr_zile = calendar.monthrange(an, luna)[1]
    if start % 7 != date(an, luna, 1).weekday() or numere[start:start + nr_zile] != list(range(1, nr_zile + 1)):
        return None
    rez = {}
    for i in range(nr_zile):
        m = re.search(r"€\s*([\d.,]+)", zile[start + i])
        if m:
            pret = float(m.group(1).replace(",", ""))
            if pret > 0:  # 0,00 înseamnă fără locuri
                rez[date(an, luna, i + 1)] = pret
    return rez


def ruta_din_text(t):
    """„Chișinău (RMO) … Milano (BGY)” -> [(Chișinău, RMO), (Milano, BGY)]"""
    return [(n.strip(), c) for n, c in re.findall(r"([^\n()]+?)\s*\(([A-Z]{3})\)", t)][:2]


def hisky(page, cfg, azi):
    """Întoarce {cod: {nume, link, dus: {data: preț}, intors: {data: preț}}}"""
    plecare = cfg["plecare"]
    page.goto(f"{HISKY}destinatii?tour_type=roundtrip&Origin1={plecare}", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector('a[href*="Destination1="]', state="attached", timeout=30000)
    hrefuri = page.eval_on_selector_all('a[href*="Destination1="]', "x => x.map(a => a.getAttribute('href'))")
    coduri = sorted({m.group(1) for h in hrefuri if f"Origin1={plecare}" in h
                     and (m := re.search(r"Destination1=([A-Z]{3})", h))})
    rute, erori = {}, []
    for cod in coduri:
        try:
            ruta = hisky_ruta(page, plecare, cod, cfg, azi)
            if ruta["dus"] and ruta["intors"]:
                rute[cod] = ruta
        except Exception as e:
            erori.append(f"{cod}: {type(e).__name__}")
    if not rute:
        raise RuntimeError("nicio rută citită " + ", ".join(erori)[:200])
    return rute, erori


def hisky_ruta(page, plecare, cod, cfg, azi):
    link = f"{HISKY}cele-mai-mici-preturi?tour_type=roundtrip&Origin1={plecare}&Destination1={cod}"
    page.goto(link, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_function(f"() => ({JS_SECTIUNI})().length >= 2", timeout=30000)
    limita = azi + timedelta(days=round(cfg["luni_inainte"] * 30.5))
    ruta = {"nume": cod, "link": link, "dus": {}, "intors": {}}
    for i in range(2):
        sec = page.evaluate(JS_SECTIUNI)[i]
        capete = ruta_din_text(sec["text"])
        if len(capete) < 2:
            raise RuntimeError("ruta lipsește din pagină")
        sens = "dus" if capete[0][1] == plecare else "intors"
        ruta["nume"] = (capete[1] if sens == "dus" else capete[0])[0]
        for luna in luni_disponibile(page, i):
            an, l = luna_din_text(luna)
            if date(an, l, 1) > limita:
                break
            preturi = citeste_luna(page, i, luna)
            for zi, pret in (preturi or {}).items():
                if azi < zi <= limita:
                    ruta[sens][zi] = pret
    return ruta


def _buton(page, i):
    return page.locator("button").filter(has_text=re.compile(rf"^\s*({'|'.join(LUNI)}) \d{{4}}\s*$", re.I)).nth(i)


def _optiuni(page, i):
    # elementele frunză de lângă buton, care conțin doar o lună
    return _buton(page, i).locator("xpath=..").locator("*:not(button)").filter(
        has_text=re.compile(rf"^\s*({'|'.join(LUNI)}) \d{{4}}\s*$", re.I))


def luni_disponibile(page, i):
    curenta = _buton(page, i).inner_text().strip()
    _buton(page, i).click()
    try:
        _optiuni(page, i).first.wait_for(state="visible", timeout=5000)
        luni = [t.strip() for t in _optiuni(page, i).all_inner_texts()]
    except Exception:
        luni = []
    page.keyboard.press("Escape")
    return list(dict.fromkeys([x for x in luni if x] or [curenta]))


def citeste_luna(page, i, luna):
    if _buton(page, i).inner_text().strip().lower() != luna.lower():
        opt = _optiuni(page, i).filter(has_text=luna).first
        if not opt.is_visible():
            _buton(page, i).click()
        opt.click(timeout=5000)
    for _ in range(20):  # până la 6 secunde pentru încărcarea lunii
        page.wait_for_timeout(300)
        sectiuni = page.evaluate(JS_SECTIUNI)
        if len(sectiuni) > i and sectiuni[i]["luna"].lower() == luna.lower():
            preturi = preturi_din_calendar(luna, sectiuni[i]["zile"])
            if preturi is not None:
                return preturi
    return None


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
