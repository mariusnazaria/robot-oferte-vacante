import json,re
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
A,B="2027-01-19","2027-01-22"
S={
"Hostelworld":f"https://www.hostelworld.com/pwa/wds/s?q=Milan,%20Italy&country=Italy&city=Milan&type=city&id=36&from={A}&to={B}&guests=2&page=1",
"Agoda":f"https://www.agoda.com/ro-ro/search?textToSearch=Milano&checkIn={A}&checkOut={B}&rooms=1&adults=2&priceCur=EUR&sort=priceLowToHigh&hotelStarRating=2,3",
"HotelsCombined":f"https://www.hotelscombined.com/hotels/Milan,Italy-c36930/{A}/{B}/2adults",
"Momondo":f"https://www.momondo.com/hotels/Milan/{A}/{B}/2adults",
"Hotelscan":f"https://hotelscan.com/ro/search?q=Milan&checkin={A}&checkout={B}&rooms=2",
"Hometogo":f"https://www.hometogo.com/milan/","Vrbo":"https://www.vrbo.com/","Ostrovok":"https://ostrovok.ru/","Zenhotels":"https://www.zenhotels.com/hotel/italy/milan/",
"Travelminit":"https://travelminit.ro/","Lastminute":"https://www.lastminute.com/hotels/italy/milan","Holidu":"https://www.holidu.com/","BBHotels":"https://www.hotel-bb.com/en/city/milan","Accor":"https://all.accor.com/","Esky":"https://www.esky.ro/hoteluri/ci/mil/hoteluri-milano","Eurobookings":"https://www.eurobookings.com/milan-hotels-it/","Hotellook":"https://search.hotellook.com/",
}
def reguli(txt,cale):
    gr,ag,reg=[],[],[]
    for l in txt.splitlines():
        l=l.split("#")[0].strip()
        if ":" not in l: continue
        k,v=[x.strip() for x in l.split(":",1)]; k=k.lower()
        if k=="user-agent":
            if reg: gr.append((ag,reg)); ag,reg=[],[]
            ag.append(v)
        elif k in("allow","disallow") and ag: reg.append((k,v))
    gr.append((ag,reg)); best=(-1,True)
    for ag,reg in gr:
        if "*" in ag:
            for k,v in reg:
                if v and re.match(re.escape(v).replace(r"\*",".*").replace(r"\$","$"),cale): best=max(best,(len(v),k=="allow"))
    return best[1]
with sync_playwright() as p:
    b=p.chromium.launch()
    for n,u in S.items():
        c=b.new_context(locale="ro-RO"); pg=c.new_page()
        try:
            s=urlsplit(u); x=c.request.get(f"{s.scheme}://{s.netloc}/robots.txt",timeout=15000)
            ok=reguli(x.text(),s.path+("?"+s.query if s.query else "")) if x.ok else f"http{x.status}"
            if ok is False: print("ZebraT",n,"INTERZIS"); continue
            r=pg.goto(u,wait_until="domcontentloaded",timeout=40000); pg.wait_for_timeout(12000); t=" ".join(pg.locator("body").inner_text().split())
            print("ZebraT",n,ok,r.status,pg.url[:130],"|",pg.title()[:70],len(t),re.findall(r"(?:€|\$|EUR|RON)\s?\d[\d.,]*|\d[\d.,]*\s?(?:€|RON|lei|EUR)",t)[:8],t[:250])
        except Exception as e: print("ZebraT",n,str(e).split("\n")[0][:140])
        c.close()
