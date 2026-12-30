"""Cea mai ieftină cazare pentru datele zborului, prin LiteAPI (Nuitée)."""
import json
import os
import re
import urllib.error
import urllib.request

URL = "https://api.liteapi.travel/v3.0/hotels/rates"
RAZA = 8000  # metri de la centru
CENTRU = {"amsterdam": (52.3731, 4.8926), "antalya": (36.8848, 30.7040), "atena": (37.9755, 23.7348), "baku": (40.3777, 49.8920),
          "barcelona": (41.3870, 2.1701), "bologna": (44.4938, 11.3426), "bruxelles": (50.8467, 4.3525), "bucurești": (44.4361, 26.1027),
          "dortmund": (51.5139, 7.4653), "dubai": (25.2048, 55.2708), "dublin": (53.3498, -6.2603), "dusseldorf": (51.2254, 6.7763),
          "frankfurt": (50.1109, 8.6821), "hamburg": (53.5503, 9.9928), "istanbul": (41.0082, 28.9784), "lisabona": (38.7139, -9.1394),
          "londra": (51.5074, -0.1278), "milan": (45.4642, 9.1900), "nisa": (43.7009, 7.2684), "paris": (48.8566, 2.3522),
          "praga": (50.0875, 14.4213), "roma": (41.8967, 12.4822), "sharm-el-sheikh": (27.9158, 34.3300), "stuttgart": (48.7758, 9.1829),
          "tbilisi": (41.6938, 44.8015), "tel-aviv": (32.0809, 34.7806), "varșovia": (52.2297, 21.0122), "veneția": (45.4375, 12.3358),
          "verona": (45.4384, 10.9916), "viena": (48.2085, 16.3721)}
APARTAMENT = re.compile(r"apart|studio|\bflat|residence|\bloft|\bsuites?\b", re.I)
COMUN = re.compile(r"hostel|dorm|capsul|shared|bed in|bunk", re.I)


class CazareIndisponibila(Exception):
    pass


def activa():
    return bool(os.environ.get("LITEAPI_KEY", "").strip())


def cere(corp):
    r = urllib.request.Request(URL, json.dumps(corp).encode(), {
        "X-API-Key": os.environ["LITEAPI_KEY"].strip(), "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=45) as x:
            return json.load(x)
    except urllib.error.HTTPError as e:
        if e.code in (204, 404):
            return {}
        raise CazareIndisponibila(f"LiteAPI: {e.code}") from None
    except Exception as e:
        raise CazareIndisponibila(f"LiteAPI: {type(e).__name__}") from None


def camere(raspuns, doar_apartamente):
    """Toate camerele private din răspuns, cu prețul întregului sejur."""
    hoteluri = {h.get("id"): h for h in raspuns.get("hotels") or []}
    for h in raspuns.get("data") or []:
        info = hoteluri.get(h.get("hotelId"), {})
        nume = info.get("name") or ""
        for tip in h.get("roomTypes") or []:
            tarif = (tip.get("rates") or [{}])[0]
            camera = tarif.get("name") or ""
            pret = tip.get("offerRetailRate") or ((tarif.get("retailRate") or {}).get("total") or [{}])[0]
            if not nume or not pret.get("amount") or pret.get("currency", "EUR") != "EUR" or COMUN.search(f"{nume} {camera}"):
                continue
            if doar_apartamente and not APARTAMENT.search(nume):
                continue
            yield {"nume": nume, "pret": float(pret["amount"]), "masa": tarif.get("boardName") or "",
                   "camera": camera, "poza": info.get("main_photo") or info.get("thumbnail") or None}


def cea_mai_ieftina(cod, plecare, retur, persoane):
    if cod not in CENTRU:
        return None
    lat, lon = CENTRU[cod]
    corp = {"checkin": plecare.isoformat(), "checkout": retur.isoformat(), "currency": "EUR", "guestNationality": "MD",
            "occupancies": [{"adults": persoane}], "latitude": lat, "longitude": lon, "radius": RAZA,
            "limit": 500, "timeout": 12, "maxRatesPerHotel": 1, "includeHotelData": True}
    gasite = list(camere(cere({**corp, "starRating": [2, 2.5, 3, 3.5]}), False)) + list(camere(cere(corp), True))
    return min(gasite, key=lambda c: c["pret"], default=None)
