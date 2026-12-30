"""Decide ce este ofertă și cum arată mesajul."""
from datetime import date, timedelta
from html import escape
from statistics import median
from urllib.parse import quote, urlencode

from surse import LUNI

MESE = {"UAI": "ultra all inclusive", "AI": "all inclusive", "FB": "pensiune completă",
        "HB": "demipensiune", "BB": "mic dejun", "RO": "fără masă"}
ZILE_ISTORIC = 60
MINIM_PRETURI = 4


def noteaza_istoric(istoric, cod, ruta, azi):
    """Păstrează o dată pe zi prețul median pentru fiecare sens și lună."""
    limita = (azi - timedelta(days=ZILE_ISTORIC)).isoformat()
    for sens in ("dus", "intors"):
        pe_luni = {}
        for zi, pret in ruta[sens].items():
            pe_luni.setdefault(zi.strftime("%Y-%m"), []).append(pret)
        for luna, preturi in pe_luni.items():
            if len(preturi) < MINIM_PRETURI:
                continue
            serie = istoric.setdefault(f"{cod}/{sens}/{luna}", {})
            serie.setdefault(azi.isoformat(), round(median(preturi), 2))
            for vechi in [d for d in serie if d < limita]:
                del serie[vechi]
    for cheie in [k for k in istoric if k[-7:] < azi.strftime("%Y-%m")]:
        del istoric[cheie]


def pret_obisnuit(istoric, cod, sens, zi, ruta):
    serie = istoric.get(f"{cod}/{sens}/{zi:%Y-%m}")
    if serie:
        return median(serie.values())
    if len(ruta[sens]) >= MINIM_PRETURI:
        return median(ruta[sens].values())
    return None


def oferte_zbor(cod, ruta, istoric, cfg):
    """Cea mai bună ofertă pe fiecare lună de plecare."""
    rez = {}
    for d1, p1 in ruta["dus"].items():
        t1 = pret_obisnuit(istoric, cod, "dus", d1, ruta)
        for nopti in range(cfg["nopti_min"], cfg["nopti_max"] + 1):
            d2 = d1 + timedelta(days=nopti)
            p2 = ruta["intors"].get(d2)
            t2 = pret_obisnuit(istoric, cod, "intors", d2, ruta) if p2 else None
            if not (p2 and t1 and t2):
                continue
            total, normal = (p1 + p2) * cfg["persoane"], (t1 + t2) * cfg["persoane"]
            reducere = 100 * (1 - total / normal)
            if reducere < cfg["reducere_minima"]:
                continue
            cheie = f"zbor/{cod}/{d1:%Y-%m}"
            if cheie not in rez or total < rez[cheie]["pret"]:
                rez[cheie] = {"cheie": cheie, "pret": total, "normal": normal, "reducere": reducere,
                              "plecare": d1, "retur": d2, "nume": ruta["nume"], "link": ruta["link"]}
    return list(rez.values())


def oferte_vacanta(lista, cfg, azi):
    limita = azi + timedelta(days=round(cfg["luni_inainte"] * 30.5))
    rez = []
    for o in lista:
        reducere = 100 * (1 - o["nou"] / o["vechi"])
        if reducere >= cfg["reducere_minima"] and azi < o["plecare"] <= limita \
                and cfg["nopti_min"] <= o["nopti"] <= cfg["nopti_max"]:
            rez.append({**o, "cheie": f"vacanta/{o['id']}", "pret": o["nou"], "normal": o["vechi"], "reducere": reducere})
    return rez


def de_trimis(oferte, trimise, maxim):
    """Doar ofertele noi sau mai ieftine cu cel puțin 5% decât cele deja trimise."""
    noi = [o for o in oferte if o["cheie"] not in trimise or o["pret"] <= trimise[o["cheie"]]["pret"] * 0.95]
    return sorted(noi, key=lambda o: -o["reducere"])[:maxim]


def suma(x):
    return f"{round(x):,}".replace(",", ".") + " €"


def perioada(a, b):
    la = LUNI[a.month - 1]
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day}–{b.day} {la} {b.year}"
    an = f" {a.year}" if a.year != b.year else ""
    return f"{a.day} {la}{an} – {b.day} {LUNI[b.month - 1]} {b.year}"


def linkuri_cazare(oras, a, b, persoane):
    booking = "https://www.booking.com/searchresults.ro.html?" + urlencode({
        "ss": oras, "checkin": a, "checkout": b, "group_adults": persoane, "no_rooms": 1, "group_children": 0,
        "selected_currency": "EUR", "order": "price", "nflt": "class=2;class=3"})
    airbnb = f"https://www.airbnb.com/s/{quote(oras)}/homes?" + urlencode({
        "checkin": a, "checkout": b, "adults": persoane, "currency": "EUR", "room_types[]": "Entire home/apt"})
    return booking, airbnb


def a(link, text):
    return f'<a href="{escape(link)}">{escape(text)}</a>'


def mesaj(o, cfg):
    pers = "doi" if cfg["persoane"] == 2 else f"{cfg['persoane']} persoane"
    if o["cheie"].startswith("zbor/"):
        nopti = (o["retur"] - o["plecare"]).days
        booking, airbnb = linkuri_cazare(o["nume"], o["plecare"], o["retur"], cfg["persoane"])
        return "\n".join([
            f"<b>{escape(cfg['plecare_nume'])} – {escape(o['nume'])}, −{o['reducere']:.0f}%</b>",
            f"{perioada(o['plecare'], o['retur'])}, {nopti} nopți",
            f"Zbor dus-întors HiSky: <b>{suma(o['pret'])}</b> pentru {pers} (de obicei {suma(o['normal'])})",
            "", a(o["link"], "Vezi zborul"),
            "Cazare de la cel mai mic preț: " + a(booking, "Booking") + ", " + a(airbnb, "Airbnb")])
    retur = o["plecare"] + timedelta(days=o["nopti"])
    return "\n".join([
        f"<b>{escape(o['loc'] or 'Vacanță')}, −{o['reducere']:.0f}%</b>",
        escape(o["nume"]) + (f", {o['stele']} stele" if o["stele"] else ""),
        f"{perioada(o['plecare'], retur)}, {o['nopti']} nopți" + (f", {MESE[o['masa']]}" if o["masa"] else ""),
        f"Pachet cu transport din Chișinău: <b>{suma(o['pret'])}</b> pentru doi (era {suma(o['normal'])})",
        "", a(o["link"], "Vezi oferta la Zebra Tur")])
