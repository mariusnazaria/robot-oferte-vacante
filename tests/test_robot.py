import calendar, json, sys, unittest
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse
sys.path.insert(0, str(Path(__file__).parent.parent))
from playwright.sync_api import sync_playwright
import oferte, surse
from imagine import imagine

CFG = json.loads((Path(__file__).parent.parent / "config.json").read_text("utf-8"))
AZI = date(2026, 12, 30)
HTML = """<h2>Cheap flight offers</h2><main id=m></main><script>
const L=['Ianuarie','Februarie','Martie','Aprilie','Mai','Iunie','Iulie','August','Septembrie','Octombrie','Noiembrie','Decembrie'];
const luni=[[2026,11],[2027,0],[2027,1],[2027,2]];
function pret(s,y,m,d){ if(y==2026&&d==19) return '39.99'; if(y==2026) return d==30?'119.99':'';
  if(m==1&&d==10&&s==0) return '29.99'; if(m==1&&d==14&&s==1) return '39.99'; if(m==1&&d==16) return '0.00';
  return d%4==2?'100.00':'';}
function sectiune(s){const r=document.createElement('div');
 r.innerHTML=`<div class=r><img>${s?'Milano (BGY)':'Chișinău (RMO)'} <img>${s?'Chișinău (RMO)':'Milano (BGY)'}</div><div><div class=dd><button></button><div class=menu hidden></div></div><div class=g></div></div>`;
 const b=r.querySelector('button'),menu=r.querySelector('.menu'),g=r.querySelector('.g');
 function arata([y,m]){b.textContent=L[m]+' '+y;menu.hidden=true;setTimeout(()=>{ // grila vine mai târziu decât titlul
  const a=(new Date(y,m,1).getDay()+6)%7,n=new Date(y,m+1,0).getDate(),pn=new Date(y,m,0).getDate();let h='<div>';
  for(let i=0;i<42;i++){const d=i-a+1;const p=d>=1&&d<=n?pret(s,y,m,d):'';
   h+=`<div class=z>${d<1?pn+d:d>n?d-n:d}${p?`<span style="display:block">€ ${p}</span>`:''}</div>`;if(i%7==6)h+='</div><div>';}
  g.innerHTML=h+'</div>';},700);}
 b.onclick=()=>{menu.hidden=!menu.hidden};
 luni.forEach(x=>{const o=document.createElement('div');o.textContent=L[x[1]]+' '+x[0];o.onclick=()=>arata(x);menu.append(o)});
 arata(luni[0]);return r;}
document.getElementById('m').append(sectiune(0),sectiune(1));</script>"""
ZEBRA = """<h2>Oferte fierbinți în Egipt</h2><a href="/oferta/zo-8m7?hotel=x&plecare=2027-01-23&nopti=7&ocupare=2a"><div><span>−31 %</span></div><div>
<h3>Royal Albatros <span role=img aria-label="5 stele"></span></h3><p>Sharm El Sheikh</p><p>23 ian · 7 nopți · AI</p>
<p><del>1.917 €</del> 1.323 €</p><p>scăzut acum 2 ore</p></div></a>
<a href="/oferta/zo-xd1?hotel=y&plecare=2027-05-12&nopti=7&ocupare=2a"><h3>Catty <span role=img aria-label="4 stele"></span></h3>
<p>Side</p><p>12 mai · 7 nopți · AI</p><p><del>1.197 €</del><b>848 €</b></p></a>"""


class Citire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.b = cls.pw.chromium.launch()
        cls.page = cls.b.new_page(locale="ro-RO")
        def raspunde(r):
            u = r.request.url
            t = ZEBRA if "zebratur" in u else HTML if "cele-mai" in u else \
                '<a href="cele-mai-mici-preturi?tour_type=roundtrip&Origin1=RMO&Destination1=BGY">x</a>'
            r.fulfill(body="<meta charset=utf-8>" + t, content_type="text/html")
        cls.page.route("**/*", raspunde)

    @classmethod
    def tearDownClass(cls):
        cls.b.close(); cls.pw.stop()

    def test_hisky(self):
        rute, erori = surse.hisky(self.page, CFG, AZI)
        self.assertEqual(erori, [])
        r = rute["BGY"]
        self.assertEqual(r["nume"], "Milano")
        self.assertEqual(r["dus"][date(2027, 2, 10)], 29.99)
        self.assertEqual(r["intors"][date(2027, 2, 14)], 39.99)
        self.assertNotIn(date(2027, 2, 16), r["dus"])
        self.assertNotIn(date(2026, 12, 19), r["dus"])
        self.assertTrue(any(d.month == 3 for d in r["intors"]))
        ist = {}
        oferte.noteaza_istoric(ist, "BGY", r, AZI)
        o = oferte.oferte_zbor("BGY", r, ist, CFG)
        self.assertEqual(len(o), 1)
        self.assertEqual((o[0]["plecare"], o[0]["retur"]), (date(2027, 2, 10), date(2027, 2, 14)))
        self.assertAlmostEqual(o[0]["pret"], 139.96)
        self.assertAlmostEqual(o[0]["normal"], 400)
        m = oferte.prezentare(o[0], CFG); print("\n" + m["text"])
        self.assertEqual(len(m["butoane"][1]), 2)
        Path("/tmp/zbor.jpg").write_bytes(imagine(self.b, **m["imagine"]))

    def test_zebra(self):
        l = surse.zebra(self.page)
        self.assertEqual(len(l), 2)
        o = oferte.oferte_vacanta(l, CFG, AZI)
        self.assertEqual([x["id"] for x in o], ["zo-8m7"])  # a doua are doar 29%
        m = oferte.prezentare(o[0], CFG); print("\n" + m["text"])
        self.assertIn("<b>Sharm El Sheikh, Egipt</b>\nRoyal Albatros ★★★★★", m["text"])
        self.assertIn("Economisești 594 €", m["text"])
        Path("/tmp/vacanta.jpg").write_bytes(imagine(self.b, **m["imagine"]))


class Reguli(unittest.TestCase):
    def test_luna_gresita_e_respinsa(self):
        dec = ["30"] + [str(i) for i in range(1, 32)]
        self.assertIsNone(surse.preturi_din_calendar("Ianuarie 2027", dec))
        self.assertEqual(surse.preturi_din_calendar("Decembrie 2026", dec), {})

    def test_robots(self):
        import io
        from unittest.mock import patch
        with patch("urllib.request.urlopen", lambda *a, **k: io.BytesIO(b"User-agent: *\nDisallow: /oferta/")):
            self.assertTrue(surse.permis("https://x.md/oferte-fierbinti"))
            self.assertFalse(surse.permis("https://x.md/oferta/1"))

    def test_nu_repeta(self):
        o = {"cheie": "k", "pret": 98, "reducere": 40}
        self.assertEqual(oferte.de_trimis([o], {"k": {"pret": 100}}, 5), [])
        self.assertEqual(len(oferte.de_trimis([{**o, "pret": 90}], {"k": {"pret": 100}}, 5)), 1)

    def test_link_cazare(self):
        b, _ = oferte.linkuri_cazare("Milano", AZI, AZI + timedelta(3), 2)
        self.assertEqual(parse_qs(urlparse(b).query)["checkin"], ["2026-12-30"])


if __name__ == "__main__":
    unittest.main()
