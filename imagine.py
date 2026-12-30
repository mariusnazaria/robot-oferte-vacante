"""Imaginea ofertei: fotografia, destinația și prețul, lizibile pe telefon."""
import base64
from html import escape

HTML = """<meta charset=utf-8><style>
*{{margin:0;box-sizing:border-box}} body{{width:1080px;height:810px;font-family:"Liberation Sans",Arial,sans-serif;color:#fff}}
.c{{position:relative;width:1080px;height:810px;overflow:hidden;background:#12324a}}
img{{width:100%;height:100%;object-fit:cover;display:block}}
.u{{position:absolute;inset:0;background:linear-gradient(to top,rgba(6,20,32,.92) 0,rgba(6,20,32,.72) 32%,rgba(6,20,32,0) 62%)}}
.r{{position:absolute;top:36px;left:36px;background:#ffd23f;color:#12202c;font-size:56px;font-weight:700;padding:10px 26px;border-radius:14px}}
.j{{position:absolute;left:44px;right:44px;bottom:38px;display:flex;justify-content:space-between;align-items:flex-end;gap:36px}}
.d{{font-size:{marime}px;font-weight:700;line-height:1.08}} .t{{font-size:38px;margin-top:12px}}
.p{{text-align:right;white-space:nowrap}} .v{{font-size:38px;opacity:.85}} .taiat{{text-decoration:line-through}} .n{{font-size:92px;font-weight:700;line-height:1}}
</style><div class=c>{img}<div class=u></div><div class=r>{eticheta}−{reducere}%</div>
<div class=j><div><div class=d>{titlu}</div><div class=t>{sub}</div></div>
<div class=p><div class="v {taiat}">{vechi}</div><div class=n>{nou}</div></div></div></div>"""


def imagine(browser, titlu, sub, vechi, nou, reducere, poza=None, eticheta="", taiat=True):
    page = browser.new_page(viewport={"width": 1080, "height": 810})
    try:
        img = ""
        if poza:
            r = page.request.get(poza, timeout=20000)
            if r.ok and r.headers.get("content-type", "").startswith("image/"):
                img = f'<img src="data:{r.headers["content-type"]};base64,{base64.b64encode(r.body()).decode()}">'
        page.set_content(HTML.format(img=img, titlu=escape(titlu), sub=escape(sub), vechi=vechi, nou=nou,
                                     reducere=round(reducere), eticheta=escape(eticheta), taiat="taiat" if taiat else "", marime=68 if len(titlu) < 22 else 54))
        page.evaluate("() => Promise.all([...document.images].map(i => i.decode().catch(() => i.remove())))")
        return page.locator(".c").screenshot(type="jpeg", quality=88)
    finally:
        page.close()
