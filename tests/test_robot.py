import io, json, sys, unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
sys.path.insert(0, str(Path(__file__).parent.parent))
from playwright.sync_api import sync_playwright
import cazare, oferte, robot, surse
from imagine import imagine

CFG = json.loads((Path(__file__).parent.parent / "config.json").read_text("utf-8"))
LARG = {**CFG, "buget_total": 5000}
AZI = date(2026, 12, 30)
RAND = lambda a, b, p, d="direct": f"""<li><div><span style="display:block">{a}</span><span style="display:block">Chișinău - Milano</span><img alt="Wizz Air Malta"><div>{d}</div></div>
<div><span style="display:block">{b}</span><span style="display:block">Milano - Chișinău</span><img alt="Wizz Air Malta"><div>{d}</div></div><button style="display:block">Preț de la {p} €</button></li>"""
RUTA = """<button role=tab id=x-trigger-round-trip data-state=inactive>Dus-întors</button><div role=tabpanel id=x-content-round-trip></div><script>
setTimeout(()=>{document.querySelector('button').onmousedown=e=>{e.target.dataset.state='active';document.querySelector('[role=tabpanel]').innerHTML=`%s`}},900)</script>""" % (
    "".join([RAND("19 ian. (mar)", "25 ian. (lun)", 73), RAND("22 ian. (vin)", "29 ian. (vin)", 73), RAND("24 ian. (dum)", "29 ian. (vin)", 73),
             RAND("1 mar. (lun)", "4 mar. (joi)", 45), RAND("4 mar. (joi)", "11 mar. (joi)", 73), RAND("5 mar. (vin)", "30 mar. (mar)", 20),
             RAND("6 mar. (sâm)", "9 mar. (mar)", 99, "1 escală")]))
ZEBRA = """<h2>Oferte fierbinți în Egipt</h2><a href="/oferta/zo-8m7?hotel=x&plecare=2027-01-23&nopti=7&ocupare=2a"><div><span>−31 %</span></div><div>
<h3>Royal Albatros <span role=img aria-label="5 stele"></span></h3><p>Sharm El Sheikh</p><p>23 ian · 7 nopți · AI</p>
<p><s>1.917 €</s> 1.323 €</p><p>scăzut acum 2 ore</p></div></a>
<a href="/oferta/zo-xd1?hotel=y&plecare=2027-05-12&nopti=7&ocupare=2a"><h3>Catty <span role=img aria-label="4 stele"></span></h3>
<p>Side</p><p>12 mai · 7 nopți · AI</p><p><s>1.197 €</s><b>848 €</b></p></a>"""
JOIN = """<a href="/ro/hotel/61653?stay=7&date=2027-03-26&origin=325"><img src="https://x/1.webp"><h2><span>Flora Hotel</span>
<div data-test-id="hotel-rating"> 4</div></h2><p>Cyprus • Protaras </p><p>1 911 € / 273 €</p></a>"""


class Citire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.b = cls.pw.chromium.launch()
        cls.page = cls.b.new_page(locale="ro-RO")
        def raspunde(r):
            u = r.request.url
            t = ZEBRA if "zebratur" in u else JOIN if "joinup" in u else RUTA if "ora%C8%99e" in u else \
                '<a href="https://www.zbor.md/orașe/chișinău-milan">x</a>'
            r.fulfill(body="<meta charset=utf-8>" + t, content_type="text/html")
        cls.page.route("**/*", raspunde)

    @classmethod
    def tearDownClass(cls):
        cls.b.close(); cls.pw.stop()

    def test_zbor(self):
        rute, erori = surse.zbor(self.page, CFG, AZI)
        self.assertEqual(erori, [])
        r = rute["milan"]
        self.assertEqual((r["nume"], len(r["zboruri"])), ("Milano", 7))
        self.assertEqual([z["direct"] for z in r["zboruri"]].count(False), 1)
        ist = {}
        o = oferte.oferte_zbor("milan", r, ist, CFG, AZI)
        self.assertEqual(len(o), 1)  # 20 € are 25 de nopți, deci nu intră
        self.assertEqual((o[0]["plecare"], o[0]["retur"], o[0]["pret"], o[0]["normal"]),
                         (date(2027, 3, 1), date(2027, 3, 4), 90, 146))
        self.assertEqual(ist, {"zbor/milan/direct": {"2026-12-30": 73}})
        m = oferte.prezentare(o[0], CFG)
        self.assertIn("/rmo/mila/270301/270304/", m["butoane"][0][1]["url"])
        imagine(self.b, **m["imagine"])

    def test_zebra(self):
        lista = surse.zebra(self.page)
        self.assertEqual(oferte.oferte_vacanta(lista, CFG, AZI, "Zebra Tur"), [])  # peste 500 €
        o = oferte.oferte_vacanta(lista, LARG, AZI, "Zebra Tur")
        self.assertEqual([x["id"] for x in o], ["zo-8m7"])  # a doua are doar 29%
        m = oferte.prezentare(o[0], CFG)
        self.assertIn("<b>Sharm El Sheikh, Egipt</b>\nRoyal Albatros ★★★★★", m["text"])
        self.assertIn("Economisești 594 €", m["text"])
        self.assertEqual(m["butoane"][0][0]["text"], "Vezi oferta la Zebra Tur")

    def test_joinup(self):
        l = surse.joinup(self.page, AZI)
        self.assertEqual((l[0]["nou"], l[0]["loc"], l[0]["stele"]), (1911, "Protaras, Cyprus", "4"))
        ist = {}
        self.assertEqual(oferte.oferte_joinup(l, ist, CFG, AZI), [])
        ist["joinup/" + l[0]["id"]] = {f"2026-12-{z}": 3000 for z in range(20, 26)}
        o = oferte.oferte_vacanta(oferte.oferte_joinup(l, ist, CFG, AZI), LARG, AZI, "Join Up")
        self.assertEqual((len(o), o[0]["normal"]), (1, 3000))


RATE = lambda i, pret, camera="Double Room", masa="Room Only": {"hotelId": i, "roomTypes": [{"offerRetailRate": {"amount": pret, "currency": "EUR"},
    "rates": [{"name": camera, "boardName": masa}]}]}


class Cazare(unittest.TestCase):
    def raspuns(self, corp):
        self.corpuri.append(corp)
        nume = {"a": "Hotel Uno", "b": "Hostel Duo", "c": "Porta Apartments", "d": "Grand Palace"}
        h = [{"id": k, "name": v, "main_photo": ""} for k, v in nume.items()]
        if "starRating" in corp:
            return {"data": [RATE("a", 190, masa="Breakfast Included"), RATE("b", 60)], "hotels": h}
        return {"data": [RATE("c", 180), RATE("d", 100), RATE("a", 20, "Bed in 6-Bed Dormitory")], "hotels": h}

    def test_alege_si_limiteaza(self):
        self.corpuri = []
        o = {"cheie": "zbor/milan/2027-03", "cod": "milan", "nume": "Milano", "pret": 90, "normal": 146, "reducere": 38, "direct": True,
             "companii": ["Wizz Air"], "plecare": date(2027, 3, 1), "retur": date(2027, 3, 4), "link": "https://www.zbor.md/"}
        scump = {**o, "cheie": "zbor/milan/2027-04", "pret": 340}
        stare = []
        with patch.dict("os.environ", {"LITEAPI_KEY": "x"}), patch.object(cazare, "cere", self.raspuns):
            rez = robot.adauga_cazare([o, scump], CFG, stare)
        self.assertEqual([(x["pret"], x["cazare"]["nume"]) for x in rez], [(270, "Porta Apartments")])  # 340 + 180 trece de 500
        self.assertEqual(self.corpuri[0]["checkin"], "2027-03-01")
        m = oferte.prezentare(rez[0], CFG); print("\n" + m["text"])
        self.assertIn("<b>Total: 270 €</b> pentru doi", m["text"])
        pw = sync_playwright().start(); b = pw.chromium.launch()
        Path("/tmp/zbor.jpg").write_bytes(imagine(b, **m["imagine"])); b.close(); pw.stop()

    def test_toate_rutele_au_centru(self):
        self.assertEqual(set(cazare.CENTRU), set(oferte.SKYSCANNER))


class Reguli(unittest.TestCase):
    def test_data(self):
        self.assertEqual(surse.data_scurta("19 ian. (mar)", AZI), date(2027, 1, 19))
        self.assertIsNone(surse.data_scurta("19 ian. (joi)", AZI))
        self.assertIsNone(surse.data_scurta("Chișinău - Milano", AZI))

    def test_robots(self):
        with patch("urllib.request.urlopen", lambda *a, **k: io.BytesIO(b"User-agent: *\nDisallow: /oferta/")):
            self.assertTrue(surse.permis("https://x.md/oferte-fierbinti"))
            self.assertFalse(surse.permis("https://x.md/oferta/1"))

    def test_escala_scumpa_nu_e_oferta(self):
        z = lambda p, d: {"plecare": date(2027, 2, 1), "retur": date(2027, 2, 5), "pret": p, "direct": d, "companii": []}
        ruta = {"nume": "București", "link": "x", "zboruri": [z(78, True)] * 6 + [z(324, False)] * 6 + [z(160, False)]}
        self.assertEqual(oferte.oferte_zbor("bucurești", ruta, {}, CFG, AZI), [])
        ruta["zboruri"].append(z(50, True))
        self.assertEqual([o["pret"] for o in oferte.oferte_zbor("bucurești", ruta, {}, CFG, AZI)], [100])

    def test_nu_repeta(self):
        o = {"cheie": "k", "pret": 98, "reducere": 40}
        self.assertEqual(oferte.de_trimis([o], {"k": {"pret": 100}}, 5), [])
        self.assertEqual(len(oferte.de_trimis([{**o, "pret": 90}], {"k": {"pret": 100}}, 5)), 1)

    def test_link_cazare(self):
        b, _ = oferte.linkuri_cazare("Milano", AZI, AZI + timedelta(3), 2)
        self.assertEqual(parse_qs(urlparse(b).query)["checkin"], ["2026-12-30"])


if __name__ == "__main__":
    unittest.main()
