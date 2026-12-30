"""Decide ce este ofertă și cum arată mesajul."""
from datetime import date, timedelta
from html import escape
from statistics import median
from urllib.parse import quote, urlencode

from surse import LUNI

MESE = {"UAI": "ultra all inclusive", "AI": "all inclusive", "FB": "pensiune completă",
        "HB": "demipensiune", "BB": "mic dejun", "RO": "fără masă"}
ZILE_ISTORIC = 60
MINIM_PRETURI = 5  # câte prețuri trebuie să știm ca să spunem ce e „de obicei”
MINIM_ZILE = 5  # câte zile urmărim un hotel fără preț vechi înainte să comparăm

# Codurile Skyscanner pentru rutele Zbor.md
SKYSCANNER = {"amsterdam": "ams", "antalya": "ayt", "atena": "ath", "baku": "gyd", "barcelona": "bcn", "bologna": "blq",
              "bruxelles": "crl", "bucurești": "otp", "dortmund": "dtm", "dubai": "dxb", "dublin": "dub", "dusseldorf": "dus",
              "frankfurt": "fra", "hamburg": "ham", "istanbul": "ista", "lisabona": "lis", "londra": "lond", "milan": "mila",
              "nisa": "nce", "paris": "pari", "praga": "prg", "roma": "rome", "sharm-el-sheikh": "ssh", "stuttgart": "str",
              "tbilisi": "tbs", "tel-aviv": "tlv", "varșovia": "waw", "veneția": "vce", "verona": "vrn", "viena": "vie"}


def noteaza(istoric, cheie, preturi, azi):
    """Păstrează o dată pe zi prețul median."""
    if preturi:
        istoric.setdefault(cheie, {}).setdefault(azi.isoformat(), round(median(preturi), 2))


def curata_istoric(istoric, azi):
    limita = (azi - timedelta(days=ZILE_ISTORIC)).isoformat()
    for cheie in list(istoric):
        istoric[cheie] = {z: p for z, p in istoric[cheie].items() if z >= limita}
        if not istoric[cheie]:
            del istoric[cheie]


def oferte_zbor(cod, ruta, istoric, cfg, azi):
    """Cea mai ieftină ofertă pe fiecare lună, față de cea mai ieftină variantă obișnuită (direct sau cu escală)."""
    rez = {}
    limita = azi + timedelta(days=round(cfg["luni_inainte"] * 30.5))
    obisnuite = []
    for direct in (True, False):
        preturi = [z["pret"] for z in ruta["zboruri"] if z["direct"] == direct]
        serie = f"zbor/{cod}/{'direct' if direct else 'escala'}"
        if len(preturi) >= MINIM_PRETURI:
            noteaza(istoric, serie, preturi, azi)
        if istoric.get(serie):
            obisnuite.append(median(istoric[serie].values()))
    if not obisnuite:
        return []
    normal = min(obisnuite)
    for z in ruta["zboruri"]:
        nopti = (z["retur"] - z["plecare"]).days
        reducere = 100 * (1 - z["pret"] / normal)
        if reducere < cfg["reducere_minima"] or not cfg["nopti_min"] <= nopti <= cfg["nopti_max"] \
                or not azi < z["plecare"] <= limita:
            continue
        cheie = f"zbor/{cod}/{z['plecare']:%Y-%m}"
        pret = z["pret"] * cfg["persoane"]
        if pret > cfg["buget_total"]:
            continue
        if cheie not in rez or pret < rez[cheie]["pret"]:
            rez[cheie] = {**z, "cheie": cheie, "cod": cod, "pret": pret, "normal": normal * cfg["persoane"],
                          "reducere": reducere, "nume": ruta["nume"], "link": ruta["link"]}
    return list(rez.values())


def cu_cazare(o, caz):
    """Prețul ofertei devine totalul: zbor plus cazare."""
    return {**o, "zbor": o["pret"], "cazare": caz, "pret": o["pret"] + caz["pret"]}


def oferte_joinup(lista, istoric, cfg, azi):
    """Join Up nu arată prețul vechi: comparăm același hotel și aceeași dată cu zilele trecute."""
    cu_pret_vechi = []
    for o in lista:
        serie = f"joinup/{o['id']}"
        vechi = [p for z, p in istoric.get(serie, {}).items() if z < azi.isoformat()]
        noteaza(istoric, serie, [o["nou"]], azi)
        if len(vechi) >= MINIM_ZILE:
            cu_pret_vechi.append({**o, "vechi": median(vechi)})
    return cu_pret_vechi


def oferte_vacanta(lista, cfg, azi, agentie):
    limita = azi + timedelta(days=round(cfg["luni_inainte"] * 30.5))
    rez = []
    for o in lista:
        reducere = 100 * (1 - o["nou"] / o["vechi"])
        if reducere >= cfg["reducere_minima"] and o["nou"] <= cfg["buget_total"] and azi < o["plecare"] <= limita \
                and cfg["nopti_min"] <= o["nopti"] <= cfg["nopti_max"]:
            rez.append({**o, "cheie": f"vacanta/{o['id']}", "agentie": agentie, "pret": o["nou"], "normal": o["vechi"], "reducere": reducere})
    return rez


def de_trimis(oferte, trimise, maxim):
    """Doar ofertele noi sau mai ieftine cu cel puțin 5% decât cele deja trimise."""
    noi = [o for o in oferte if o["cheie"] not in trimise or o["pret"] <= trimise[o["cheie"]]["pret"] * 0.95]
    return sorted(noi, key=lambda o: -o["reducere"])[:maxim]


def suma(x):
    return f"{round(x):,}".replace(",", ".") + " €"


def linkuri_cazare(oras, a, b, persoane):
    booking = "https://www.booking.com/searchresults.ro.html?" + urlencode({
        "ss": oras, "checkin": a, "checkout": b, "group_adults": persoane, "no_rooms": 1, "group_children": 0,
        "selected_currency": "EUR", "order": "price", "nflt": "class=2;class=3"})
    airbnb = f"https://www.airbnb.com/s/{quote(oras)}/homes?" + urlencode({
        "checkin": a, "checkout": b, "adults": persoane, "currency": "EUR", "room_types[]": "Entire home/apt"})
    return booking, airbnb


def link_skyscanner(o, cfg):
    cod = SKYSCANNER.get(o["cod"])
    return cod and (f"https://www.skyscanner.ro/transport/zboruri/{cfg['plecare'].lower()}/{cod}/{o['plecare']:%y%m%d}/"
                    f"{o['retur']:%y%m%d}/?adultsv2={cfg['persoane']}&currency=EUR")


def masa_cazare(t):
    t = t.lower()
    return ("mic dejun inclus" if "breakfast" in t else "demipensiune" if "half" in t else "all inclusive" if "all incl" in t
            else "fără masă" if "room only" in t or "no meal" in t else "")


def data(d):
    return f"{d.day} {LUNI[d.month - 1]} {d.year}"


def prezentare(o, cfg):
    """Ce apare în mesaj: datele pentru imagine, textul și butoanele."""
    pers = "doi" if cfg["persoane"] == 2 else f"{cfg['persoane']} persoane"
    if o["cheie"].startswith("zbor/"):
        nopti = (o["retur"] - o["plecare"]).days
        booking, airbnb = linkuri_cazare(o["nume"], o["plecare"], o["retur"], cfg["persoane"])
        titlu = f"{cfg['plecare_nume']} – {o['nume']}"
        fel = "Zbor direct" if o["direct"] else "Zbor cu escală"
        sky = link_skyscanner(o, cfg)
        butoane = [[{"text": "Zbor.md", "url": o["link"]}] + ([{"text": "Skyscanner", "url": sky}] if sky else []),
                   [{"text": "Cazare Booking", "url": booking}, {"text": "Cazare Airbnb", "url": airbnb}]]
        caz, zbor = o.get("cazare"), o.get("zbor", o["pret"])
        text = [f"<b>{escape(titlu)}</b>", f"{data(o['plecare'])} – {data(o['retur'])}, {nopti} nopți", "",
                f"<b>Zbor: {suma(zbor)}</b> (de obicei {suma(o['normal'])})",
                escape(f"{fel}, dus-întors" + (f", {', '.join(o['companii'])}" if o["companii"] else "")), ""]
        if caz:
            mic_dejun = masa_cazare(caz["masa"])
            text += [f"<b>Cazare: {suma(caz['pret'])}</b>", escape(caz["nume"]) + (f", {mic_dejun}" if mic_dejun else ""), "",
                     f"<b>Total: {suma(o['pret'])}</b> pentru {pers}"]
        else:
            text += ["Cazare: vezi prețul cu butoanele de mai jos"]
        return {"imagine": {"titlu": o["nume"], "sub": f"{o['plecare'].day} {LUNI[o['plecare'].month - 1]}, {nopti} nopți",
                            "vechi": "zbor + cazare" if caz else "doar zborul", "taiat": False, "nou": suma(o["pret"]),
                            "reducere": o["reducere"], "eticheta": "Zbor ", "poza": caz and caz["poza"]},
                "text": "\n".join(text), "butoane": butoane}
    else:
        nopti, titlu, poza = o["nopti"], o["loc"], o.get("poza")
        detalii = [escape(o["nume"]) + (" " + "★" * int(o["stele"]) if o["stele"] else ""), "",
                   f"Plecare: <b>{data(o['plecare'])}</b>", f"Durata: {nopti} nopți"]
        if o["masa"]:
            detalii.append(f"Masă: {MESE[o['masa']]}")
        detalii.append("Transport din Chișinău inclus")
        vechi = "Preț vechi"
        butoane = [[{"text": f"Vezi oferta la {o['agentie']}", "url": o["link"]}]]
    text = "\n".join([f"<b>{escape(titlu)}</b>", *detalii, "", f"{vechi}: <s>{suma(o['normal'])}</s>",
                      f"Acum: <b>{suma(o['pret'])}</b> pentru {pers}",
                      f"Economisești {suma(o['normal'] - o['pret'])}"])
    zi = f"{o['plecare'].day} {LUNI[o['plecare'].month - 1]}, {nopti} nopți"
    return {"imagine": {"titlu": titlu, "sub": zi, "vechi": suma(o["normal"]), "nou": suma(o["pret"]),
                        "reducere": o["reducere"], "poza": poza}, "text": text, "butoane": butoane}
