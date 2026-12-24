#!/usr/bin/env python3
"""Generic (unbranded) DC fast-charger screen texture -> ASSET_DIR/screen.png"""
import os, sys
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, ".assets"), "screen.png")
W, H = 800, 600
im = Image.new("RGB", (W, H)); d = ImageDraw.Draw(im)
for y in range(H):
    k = y / H; d.line([(0, y), (W, y)], fill=(int(6 + 10 * k), int(14 + 18 * k), int(30 + 30 * k)))
F = os.path.join(ROOT, "fonts", "Montserrat.ttf")
def f(sz, w="Bold"):
    ft = ImageFont.truetype(F, sz)
    try: ft.set_variation_by_name(w)
    except Exception: pass
    return ft
d.text((40, 40), "DC FAST CHARGE", font=f(40), fill=(255, 196, 90))
d.rounded_rectangle([60, 150, 600, 330], radius=26, outline=(220, 230, 240), width=10)
d.rounded_rectangle([600, 200, 640, 280], radius=8, fill=(220, 230, 240))
d.rounded_rectangle([82, 172, 82 + int(496 * .78), 308], radius=16, fill=(90, 230, 140))
d.polygon([(330, 168), (270, 250), (318, 250), (296, 314), (372, 222), (322, 222), (352, 168)], fill=(10, 20, 30))
d.text((40, 380), "78%", font=f(120, "ExtraBold"), fill=(255, 255, 255))
d.text((420, 400), "150 kW", font=f(56), fill=(255, 196, 90))
d.text((420, 470), "~12 min left", font=f(36, "SemiBold"), fill=(180, 196, 214))
im.save(out); print("screen", out)
