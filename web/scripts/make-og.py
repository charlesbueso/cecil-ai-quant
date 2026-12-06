"""Render Cecil's link-preview cards (public/og/*.jpg, 1200x630) from the brand fonts and portrait.

Run after `npm run build` (it reads the built fonts): python web/scripts/make-og.py web
Needs Playwright + Pillow (pip install playwright pillow && playwright install chromium).
"""

import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

WEB = Path(sys.argv[1])          # c:/repos/cecil-ai/web
OUT = WEB / "public" / "og"
OUT.mkdir(exist_ok=True)
MEDIA = (WEB / "out" / "_next" / "static" / "media").as_uri()
PORTRAIT = (WEB / "public" / "brand" / "facundo-portrait-yellow.webp").as_uri()

CARDS = {
    "cecil": {
        "kicker": "",
        "title": "Cecil",
        "big": True,
        "sub": "Tu analista de inversiones. Ideas concretas, con números y sin rodeos.",
    },
    "invite": {
        "kicker": "Invitación",
        "title": "Te invitaron a Cecil",
        "big": False,
        "sub": "Tu analista de inversiones. Crea tu cuenta en un minuto.",
    },
    "access": {
        "kicker": "Tu acceso",
        "title": "Vuelve a Cecil",
        "big": False,
        "sub": "Pon tu contraseña y entra. Tus conversaciones te esperan.",
    },
}

CHIPS = [("Entrada, objetivo y stop", "#f4cb48"), ("Probabilidades históricas", "#e292b2"),
         ("Todo en pesos", "#5ca0de")]

HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{font-family:Fraunces;font-weight:100 900;src:url(MEDIA/e368dbf2d3b24ea3-s.p.20jfceqj9zyw9.woff2) format("woff2")}
@font-face{font-family:DM Sans;font-weight:100 1000;src:url(MEDIA/660acf689794c992-s.p.2_mbdogr7ni8i.woff2) format("woff2")}
*{box-sizing:border-box;margin:0}
html,body{width:1200px;height:630px;overflow:hidden}
body{background:#f3ead3;font-family:"DM Sans";color:#1b1714;position:relative}
.dots{position:absolute;inset:0;background-image:radial-gradient(#1b1714 1.1px,transparent 1.3px);
  background-size:14px 14px;opacity:.07}
.band{position:absolute;left:0;right:0;bottom:0;height:22px;background:#2c56b2;border-top:5px solid #1b1714}
.left{position:absolute;left:70px;top:0;bottom:22px;width:640px;display:flex;flex-direction:column;justify-content:center;gap:26px}
.kicker{align-self:flex-start;font-weight:800;font-size:24px;letter-spacing:.14em;text-transform:uppercase;
  background:#e8642c;color:#fbf6e8;border:4px solid #1b1714;box-shadow:5px 5px 0 #1b1714;padding:8px 18px;border-radius:999px}
h1{font-family:Fraunces;font-weight:900;font-variation-settings:"SOFT" 50,"WONK" 1;line-height:.95;letter-spacing:-.02em}
h1.big{font-size:168px}
h1.mid{font-size:86px}
p.sub{font-size:31px;line-height:1.3;font-weight:500;color:#3b342b;max-width:600px}
.chips{display:flex;flex-wrap:wrap;gap:12px}
.chip{font-weight:800;font-size:21px;border:3px solid #1b1714;border-radius:999px;padding:7px 16px;box-shadow:3px 3px 0 #1b1714}
.photo{position:absolute;right:62px;top:64px;width:400px;height:452px;border:6px solid #1b1714;border-radius:26px;
  box-shadow:12px 12px 0 #1b1714;overflow:hidden;transform:rotate(2.5deg);background:#f4cb48}
.photo img{width:100%;height:100%;object-fit:cover;object-position:50% 30%}
.url{position:absolute;right:70px;bottom:44px;font-weight:700;font-size:22px;color:#5f5648}
</style></head><body>
<div class="dots"></div>
<div class="left">
  KICKER
  <h1 class="SIZE">TITLE</h1>
  <p class="sub">SUB</p>
  <div class="chips">CHIPS</div>
</div>
<div class="photo"><img src="PORTRAIT"></div>
<div class="url">cecil.carlosbuesojr.com</div>
<div class="band"></div>
</body></html>"""

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1200, "height": 630})
    for name, c in CARDS.items():
        html = (HTML.replace("MEDIA", MEDIA).replace("PORTRAIT", PORTRAIT)
                .replace("KICKER", f'<span class="kicker">{c["kicker"]}</span>' if c["kicker"] else "")
                .replace("SIZE", "big" if c["big"] else "mid").replace("TITLE", c["title"])
                .replace("SUB", c["sub"])
                .replace("CHIPS", "".join(f'<span class="chip" style="background:{bg}">{t}</span>'
                                          for t, bg in CHIPS)))
        tmp = OUT.parent.parent / f".og-{name}.html"
        tmp.write_text(html, encoding="utf-8")
        pg.goto(tmp.as_uri())
        pg.evaluate("document.fonts.ready")
        pg.wait_for_timeout(300)
        png = OUT / f"{name}.png"
        pg.screenshot(path=png)
        tmp.unlink()
        Image.open(png).convert("RGB").save(OUT / f"{name}.jpg", quality=86, optimize=True, progressive=True)
        png.unlink()
        print(name, (OUT / f"{name}.jpg").stat().st_size // 1024, "KB")
    b.close()
