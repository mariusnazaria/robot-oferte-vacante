"""Rulează o căutare completă și trimite ofertele pe canalul de Telegram."""
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

import oferte
import surse
from imagine import imagine

BAZA = Path(__file__).parent
DATE = BAZA / "date"


def citeste(nume, implicit):
    f = DATE / nume
    return json.loads(f.read_text("utf-8")) if f.exists() else implicit


def scrie(nume, continut):
    DATE.mkdir(exist_ok=True)
    (DATE / nume).write_text(json.dumps(continut, ensure_ascii=False, indent=1, sort_keys=True) + "\n", "utf-8")


def telegram(metoda, poza=None, **date):
    # Nu include niciodată adresa în erori: conține cheia botului.
    if poza:
        sep = uuid.uuid4().hex
        parti = [f'--{sep}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'
                 f"{v if isinstance(v, str) else json.dumps(v)}\r\n".encode() for k, v in date.items()]
        parti.append(f'--{sep}\r\nContent-Disposition: form-data; name="photo"; filename="oferta.jpg"\r\n'
                     "Content-Type: image/jpeg\r\n\r\n".encode() + poza + f"\r\n--{sep}--\r\n".encode())
        corp, tip = b"".join(parti), f"multipart/form-data; boundary={sep}"
    else:
        corp, tip = json.dumps(date).encode(), "application/json"
    cerere = urllib.request.Request(f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN'].strip()}/{metoda}",
                                    corp, {"Content-Type": tip})
    try:
        with urllib.request.urlopen(cerere, timeout=30) as r:
            return json.load(r)["result"]
    except urllib.error.HTTPError as e:
        try:
            motiv = json.load(e).get("description", "")
        except Exception:
            motiv = ""
        raise RuntimeError(f"Telegram {metoda}: {e.code} {motiv}") from None
    except Exception as e:
        raise RuntimeError(f"Telegram {metoda}: {type(e).__name__}") from None


def gaseste_canal():
    """Canalul sau grupul în care botul a fost adăugat ca administrator sau în care s-a scris ceva."""
    stare = citeste("canal.json", {})
    if stare.get("id"):
        return stare["id"]
    for u in reversed(telegram("getUpdates", allowed_updates=["my_chat_member", "channel_post", "message"])):
        chat = (u.get("channel_post") or u.get("my_chat_member") or u.get("message") or {}).get("chat", {})
        if chat.get("type") in ("channel", "supergroup", "group"):
            scrie("canal.json", {"id": chat["id"]})
            return chat["id"]
    print("Telegram: cheia e a botului @" + telegram("getMe").get("username", "?"))
    raise RuntimeError("Nu găsesc canalul. Scrie orice mesaj în canal și pornește robotul din nou.")


def trimite(canal, text):
    telegram("sendMessage", chat_id=canal, text=text, parse_mode="HTML", link_preview_options={"is_disabled": True})


def trimite_oferte(canal, lista, cfg):
    """Trimite pe rând și întoarce fiecare ofertă imediat ce a plecat."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for o in lista:
            m = oferte.prezentare(o, cfg)
            telegram("sendPhoto", imagine(browser, **m["imagine"]), chat_id=canal, caption=m["text"],
                     parse_mode="HTML", reply_markup={"inline_keyboard": m["butoane"]})
            yield o
        browser.close()


def cauta(cfg, azi, istoric):
    gasite, stare = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="ro-RO", timezone_id="Europe/Chisinau")
        if "hisky" in cfg["surse"]:
            try:
                if not surse.permis(surse.HISKY + "cele-mai-mici-preturi"):
                    raise RuntimeError("site-ul nu permite roboți")
                rute, erori = surse.hisky(page, cfg, azi)
                for cod, ruta in rute.items():
                    oferte.noteaza_istoric(istoric, cod, ruta, azi)
                    gasite += oferte.oferte_zbor(cod, ruta, istoric, cfg)
                stare.append(f"HiSky: merge, {len(rute)} rute" + (f" ({len(erori)} necitite)" if erori else ""))
            except Exception as e:
                stare.append(f"HiSky: nu merge ({str(e).splitlines()[0][:150]})")
        try:
            if not surse.permis(surse.ZEBRA):
                raise RuntimeError("site-ul nu permite roboți")
            lista = surse.zebra(page)
            gasite += oferte.oferte_vacanta(lista, cfg, azi)
            stare.append(f"Zebra Tur: merge, {len(lista)} oferte citite")
        except Exception as e:
            stare.append(f"Zebra Tur: nu merge ({str(e).splitlines()[0][:150]})")
        browser.close()
    return gasite, stare


def main():
    cfg = json.loads((BAZA / "config.json").read_text("utf-8"))
    azi = datetime.now(ZoneInfo("Europe/Chisinau")).date()
    istoric, trimise = citeste("istoric.json", {}), citeste("trimise.json", {})
    gasite, stare = cauta(cfg, azi, istoric)
    print("\n".join(stare) + f"\nOferte sub prag: {len(gasite)}")
    limita = (azi - timedelta(days=60)).isoformat()
    trimise = {k: v for k, v in trimise.items() if v["zi"] >= limita}
    noi = oferte.de_trimis(gasite, trimise, cfg["mesaje_maxime_pe_rulare"])
    scrie("istoric.json", istoric)
    canal = gaseste_canal()
    try:
        if os.environ.get("TEST_MANUAL"):
            trimite(canal, "\n".join(["<b>Robotul funcționează</b>"] + [oferte.escape(s) for s in stare]
                                     + [f"Oferte noi: {len(noi)}"]))
        for o in trimite_oferte(canal, noi, cfg):
            trimise[o["cheie"]] = {"pret": round(o["pret"], 2), "zi": azi.isoformat()}
    finally:
        scrie("trimise.json", trimise)
    if all("nu merge" in s for s in stare):
        sys.exit("Niciun site nu a putut fi citit.")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        sys.exit(str(e))
