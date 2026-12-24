#!/usr/bin/env python3
"""2D layer for the EV explainer (same system as the car-engine overlay): captions in the top band (above y~400),
leader-line labels on projected 3D anchors (anchors.jsonl), data panels (battery, inverter waveforms, torque,
reduction, regen flow, charging comparison) and an end card with a small Designere by Sajid Ahmed credit.
Reads raw RGB24 1080x1920 frames from stdin, writes raw RGB24 to stdout.
usage: ev W H FIRST N | overlay.py FIRST N | ffmpeg ...   (or overlay.py F 1 --png in.rgb out.png)"""
import sys, json, os, math
from PIL import Image, ImageDraw, ImageFont
W, H = 1080, 1920
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
MONT = os.path.join(ROOT, "fonts", "Montserrat.ttf")
DJV = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_fc = {}
def font(size, weight="ExtraBold"):
    k = (size, weight)
    if k not in _fc:
        f = ImageFont.truetype(MONT, size)
        try: f.set_variation_by_name(weight)
        except Exception: pass
        _fc[k] = (f, ImageFont.truetype(DJV, int(size * .92)))
    return _fc[k]
MONT_MISSING = set("→↓↑≈⁻²½●○÷←")
def runs(text):
    out = []
    for ch in text:
        fb = ch in MONT_MISSING
        if out and out[-1][1] == fb: out[-1][0] += ch
        else: out.append([ch, fb])
    return out
def text_w(text, fp): return sum((fp[1] if fb else fp[0]).getlength(s) for s, fb in runs(text))
def draw_text(d, x, y, text, fp, fill):
    for s, fb in runs(text):
        f = fp[1] if fb else fp[0]
        d.text((x, y), s, font=f, fill=fill, anchor="lm"); x += f.getlength(s)
    return x
def ease(a, b, t):
    u = min(1, max(0, (t - a) / (b - a))); return u * u * (3 - 2 * u)
def fade(t, t0, t1, r=.25): return ease(t0, t0 + r, t) * (1 - ease(t1 - r, t1, t))

anchors = [json.loads(l) for l in open(os.path.join(ROOT, "anchors.jsonl"))]
WHITE = (255, 255, 255); GOLD = (232, 182, 72); BLUE = (96, 160, 255); TEAL = (70, 214, 196)
ORANGE = (255, 138, 40); GREY = (176, 182, 190); CYAN = (111, 225, 255); AMBER = (255, 186, 60)
STEEL = (200, 210, 222); GREEN = (110, 230, 150); RED = (255, 96, 70)
PH = [(255, 110, 80), (110, 235, 140), (100, 160, 255)]
def soc_at(t):
    return .62 + .02 * ease(39.6, 45.0, t) + .06 * ease(46.4, 50.6, t) + .16 * ease(51.2, 55.3, t)

CAPS = [
 (0.35, 5.45, "EXPLAINER", "How electric cars work", GOLD),
 (5.55, 7.30, "COMPLETE BREAKDOWN", "Let's look inside", GOLD),
 (7.50, 12.45, "1 · BATTERY PACK", "Cells → modules → one pack in the floor", TEAL),
 (12.55, 16.65, "1 · BATTERY PACK", "Stores energy at ≈400 V DC", TEAL),
 (16.80, 22.40, "2 · INVERTER", "Switches DC into 3-phase AC", AMBER),
 (22.45, 24.95, "2 · INVERTER", "Its frequency sets the motor speed", AMBER),
 (25.20, 32.55, "3 · ELECTRIC MOTOR", "A rotating magnetic field pulls the rotor", BLUE),
 (32.75, 38.85, "4 · REDUCTION GEAR", "One speed, ≈9 : 1, to the axle & wheels", GOLD),
 (39.00, 45.45, "5 · REGENERATIVE BRAKING", "The motor becomes a generator", GREEN),
 (45.75, 50.75, "6 · AC CHARGING", "The onboard charger turns AC into DC", CYAN),
 (50.85, 55.55, "6 · DC FAST CHARGING", "Bypasses the onboard charger", GOLD),
 (55.90, 59.85, "BATTERY · INVERTER · MOTOR · GEAR", "That's how an EV works", GOLD),
]
# labels: (t0, t1, anchor, text, colour, dx, dy)
LABELS = [
 (8.3, 12.4, "module", "battery module", TEAL, 120, 300),
 (9.5, 12.4, "cell", "cells", TEAL, -220, -260),
 (13.0, 16.4, "pack", "battery pack · ≈400 V", TEAL, 0, 300),
 (17.3, 24.6, "inverter", "inverter", AMBER, 120, -300),
 (18.5, 24.6, "dcbus", "DC in", GOLD, 260, 160),
 (19.7, 24.6, "phase", "3-phase AC out", WHITE, -200, 300),
 (25.8, 32.3, "stator", "stator", STEEL, -170, -330),
 (26.6, 32.3, "coil", "copper coils", ORANGE, 200, 330),
 (28.0, 32.3, "rotor", "rotor (magnets)", RED, -230, 380),
 (29.2, 32.3, "fieldTip", "rotating field", BLUE, 240, -260),
 (33.5, 38.6, "pinion", "motor shaft", STEEL, 220, -300),
 (34.3, 38.6, "gearInt", "reduction gears", GOLD, -200, -320),
 (35.6, 38.6, "axle", "axle → wheels", GOLD, 140, 300),
 (39.7, 45.2, "motor", "motor = generator", GREEN, 150, -320),
 (40.7, 45.2, "pack", "energy back to battery", GREEN, 0, 300),
 (41.7, 45.2, "wheelR", "wheels turn the motor", GREEN, -120, 260),
 (46.3, 50.6, "acpost", "AC charger", CYAN, 60, -360),
 (46.9, 50.6, "obc", "onboard charger", CYAN, 160, -230),
 (47.9, 50.6, "port", "charge port", STEEL, 250, 160),
 (51.3, 55.4, "dcpost", "DC fast charger", GOLD, 170, -280),
 (52.1, 55.4, "dcfast", "straight to the battery", GOLD, 130, 300),
]
def rr(d, x0, y0, x1, y1, fill, outline=None, r=None, width=3):
    r = r if r is not None else (y1 - y0) / 2
    d.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=fill, outline=outline, width=width)

def label(d, t, A, spec, ymax):
    t0, t1, name, text, col, dx, dy = spec
    a = fade(t, t0, t1)
    if a <= 0 or name not in A: return
    px, py, pz = A[name]
    if pz <= 0: return
    fp = font(34, "Bold"); tw = text_w(text, fp)
    pw, ph = tw + 44, 62
    lx, ly = px + dx, py + dy - 16 * (1 - a)
    x0 = min(max(lx - pw / 2, 28), W - 28 - pw); y0 = min(max(ly - ph / 2, 440), ymax - ph)
    cy = y0 + ph / 2
    ex = min(max(px, x0 + 22), x0 + pw - 22); ey = y0 + ph if py > cy else y0
    if not (x0 - 10 < px < x0 + pw + 10 and y0 - 10 < py < y0 + ph + 10):
        d.line([(ex, ey), (px, py)], fill=(10, 12, 16, int(150 * a)), width=8)
        d.line([(ex, ey), (px, py)], fill=(*col, int(235 * a)), width=4)
    d.ellipse([px - 9, py - 9, px + 9, py + 9], fill=(*col, int(255 * a)), outline=(10, 12, 16, int(255 * a)), width=3)
    rr(d, x0, y0, x0 + pw, y0 + ph, (12, 14, 20, int(228 * a)), (*col, int(255 * a)))
    draw_text(d, x0 + 22, cy + 1, text, fp, (255, 255, 255, int(255 * a)))

def wrap(text, fp, maxw):
    words = text.split(" "); lines = []; cur = ""
    for w_ in words:
        trial = (cur + " " + w_).strip()
        if text_w(trial, fp) <= maxw or not cur: cur = trial
        else: lines.append(cur); cur = w_
    if cur: lines.append(cur)
    return lines

def kicker(d, y, text, acc, a, fk):
    tw = text_w(text, fk)
    rr(d, 540 - tw / 2 - 20, y - 25, 540 + tw / 2 + 20, y + 25, (*acc, int(255 * a)), None)
    draw_text(d, 540 - tw / 2, y + 1, text, fk, ((12, 14, 20) if sum(acc) > 380 else (255, 255, 255)) + (int(255 * a),))

def caption(d, t):
    for t0, t1, kick, head, acc in CAPS:
        a = fade(t, t0, t1, .22)
        if a <= 0: continue
        rise = 24 * (1 - ease(t0, t0 + .35, t))
        fk = font(32, "Bold"); fh = font(58)
        lines = wrap(head, fh, 960)
        y = 150 + rise
        kicker(d, y, kick, acc, a, fk)
        y += 88
        for ln in lines:
            lw = text_w(ln, fh)
            draw_text(d, 540 - lw / 2 + 3, y + 4, ln, fh, (0, 0, 0, int(150 * a)))
            draw_text(d, 540 - lw / 2, y, ln, fh, (255, 255, 255, int(255 * a)))
            y += 70

PANEL_Y0, PANEL_Y1 = 1556, 1872
def pbox(d, a, t0, col=(255, 255, 255)):
    up = 24 * (1 - ease(t0, t0 + .5, d._t))
    rr(d, 40, PANEL_Y0 + up, 1040, PANEL_Y1 + up, (10, 12, 18, int(222 * a)), (*col, int(70 * a)), r=30, width=2)
    return PANEL_Y0 + up
def A_(c, a): return (*c, int(255 * a))
def soc_bar(d, x, y, w, soc, a, col=GREEN):
    rr(d, x, y - 18, x + w, y + 18, (30, 34, 42, int(230 * a)), (200, 206, 214, int(120 * a)), r=10, width=2)
    rr(d, x + 4, y - 14, x + 4 + (w - 8) * soc, y + 14, A_(col, a), None, r=8)
    s = f"{soc * 100:.0f}%"; draw_text(d, x + w + 18, y, s, font(30, "Bold"), A_(WHITE, a))

def battery_panel(d, t):
    a = fade(t, 8.4, 16.5, .4)
    if a <= 0: return
    y0 = pbox(d, a, 8.4, TEAL)
    draw_text(d, 80, y0 + 48, "BATTERY PACK", font(28, "Bold"), A_(TEAL, a))
    draw_text(d, 80, y0 + 126, "≈400 V DC", font(76), A_(WHITE, a))
    draw_text(d, 80, y0 + 196, "hundreds of cells · grouped into modules", font(28, "SemiBold"), A_((205, 210, 218), a))
    draw_text(d, 80, y0 + 262, "charge", font(26, "SemiBold"), A_((170, 176, 186), a))
    soc_bar(d, 190, y0 + 262, 640, soc_at(t), a, TEAL)

def inverter_panel(d, t, spd):
    a = fade(t, 17.3, 24.85, .4)
    if a <= 0: return
    y0 = pbox(d, a, 17.3, AMBER)
    draw_text(d, 80, y0 + 44, "DC IN", font(26, "Bold"), A_(GOLD, a))
    draw_text(d, 420, y0 + 44, "3-PHASE AC OUT", font(26, "Bold"), A_(AMBER, a))
    yb = y0 + 140
    d.line([(80, yb), (330, yb)], fill=A_(GOLD, a), width=6)
    draw_text(d, 345, yb, "→", font(48, "Bold"), A_((200, 206, 214), a))
    cyc = 1.0 + 5.0 * spd; ph0 = t * (2 + 10 * spd)
    for k in range(3):
        pts = []
        for i in range(0, 241):
            x = 420 + i * 2.4; u = i / 240
            pts.append((x, yb - 58 * math.sin(2 * math.pi * cyc * u - ph0 - k * 2 * math.pi / 3)))
        d.line(pts, fill=A_(PH[k], a), width=5)
    kmh = 120 * spd; v = kmh / 3.6
    hz = 4 * 9 * v / (2 * math.pi * 0.33)
    draw_text(d, 80, y0 + 262, f"speed {kmh:3.0f} km/h", font(32, "Bold"), A_(WHITE, a))
    draw_text(d, 470, y0 + 262, f"AC frequency {hz:3.0f} Hz", font(32, "Bold"), A_(AMBER, a))

def motor_panel(d, t, spd):
    a = fade(t, 25.6, 32.45, .4)
    if a <= 0: return
    y0 = pbox(d, a, 25.6, BLUE)
    draw_text(d, 80, y0 + 46, "TORQUE vs MOTOR SPEED", font(26, "Bold"), A_(BLUE, a))
    x0, x1, yb, yt = 100, 560, y0 + 272, y0 + 96
    d.line([(x0, yt - 10), (x0, yb), (x1 + 10, yb)], fill=A_((170, 176, 186), a), width=3)
    pts = []
    for i in range(101):
        u = i / 100; tq = 1.0 if u < .38 else .38 / u
        pts.append((x0 + (x1 - x0) * u, yb - (yb - yt) * tq * .92))
    d.line(pts, fill=A_(BLUE, a), width=6)
    m = ease(25.8, 27.2, t)
    d.ellipse([x0 - 12, pts[0][1] - 12, x0 + 12, pts[0][1] + 12], fill=A_(WHITE, a * m))
    draw_text(d, x0 + 10, yb + 24, "0 rpm", font(22, "SemiBold"), A_((170, 176, 186), a))
    draw_text(d, 620, y0 + 130, "Full torque", font(44), A_(WHITE, a))
    draw_text(d, 620, y0 + 182, "from 0 rpm", font(44), A_(WHITE, a))
    draw_text(d, 620, y0 + 246, "no clutch, no idle", font(28, "SemiBold"), A_((205, 210, 218), a))

def gear_panel(d, t, spd):
    a = fade(t, 33.2, 38.75, .4)
    if a <= 0: return
    y0 = pbox(d, a, 33.2, GOLD)
    draw_text(d, 80, y0 + 46, "SINGLE-SPEED REDUCTION", font(26, "Bold"), A_(GOLD, a))
    kmh = 120 * spd; wrpm = kmh / 3.6 / (2 * math.pi * 0.33) * 60; mrpm = wrpm * 9
    draw_text(d, 80, y0 + 132, f"{mrpm:,.0f}", font(64), A_(WHITE, a)); draw_text(d, 80, y0 + 196, "motor rpm", font(28, "SemiBold"), A_((205, 210, 218), a))
    draw_text(d, 420, y0 + 132, "÷ 9", font(64), A_(GOLD, a))
    draw_text(d, 650, y0 + 132, f"{wrpm:,.0f}", font(64), A_(WHITE, a)); draw_text(d, 650, y0 + 196, "wheel rpm", font(28, "SemiBold"), A_((205, 210, 218), a))
    draw_text(d, 80, y0 + 266, "typical ratio ≈9 : 1 · torque × 9 at the wheels", font(26, "SemiBold"), A_((180, 186, 196), a))

def regen_panel(d, t, spd):
    a = fade(t, 39.4, 45.35, .4)
    if a <= 0: return
    y0 = pbox(d, a, 39.4, GREEN)
    draw_text(d, 80, y0 + 46, "ENERGY FLOW WHILE SLOWING DOWN", font(26, "Bold"), A_(GREEN, a))
    nodes = ["WHEELS", "MOTOR", "INVERTER", "BATTERY"]; xs = [80, 330, 560, 820]; y = y0 + 130
    for i, (nm, x) in enumerate(zip(nodes, xs)):
        fp = font(30, "Bold"); tw = text_w(nm, fp)
        rr(d, x - 8, y - 28, x + tw + 16, y + 28, (18, 40, 28, int(230 * a)), A_(GREEN, a), r=14, width=2)
        draw_text(d, x + 4, y, nm, fp, A_(WHITE, a))
        if i < 3:
            ph = (t * 2 + i * .3) % 1; ax = x + tw + 30 + 8 * ph
            draw_text(d, ax, y, "→", font(40, "Bold"), A_(GREEN, a * (.5 + .5 * math.sin(t * 8 - i))))
    draw_text(d, 80, y0 + 206, f"speed {120 * spd:3.0f} km/h", font(30, "Bold"), A_(WHITE, a))
    draw_text(d, 80, y0 + 266, "battery", font(26, "SemiBold"), A_((170, 176, 186), a))
    soc_bar(d, 200, y0 + 266, 620, soc_at(t), a, GREEN)

def charge_panel(d, t):
    a = fade(t, 46.0, 55.6, .4)
    if a <= 0: return
    y0 = pbox(d, a, 46.0, CYAN)
    dc = ease(50.7, 51.2, t)
    rows = [("AC", "onboard charger · ~7–11 kW · hours", CYAN, 1 - dc), ("DC FAST", "50–350 kW · ~20–40 min for 10–80%", GOLD, dc)]
    for i, (k, txt, col, act) in enumerate(rows):
        y = y0 + 70 + i * 92
        al = .35 + .65 * act
        rr(d, 64, y - 36, 1016, y + 36, (*[int(c * .18) for c in col], int(220 * a * al)), (*col, int(255 * a * al)), r=18, width=3 if act > .5 else 1)
        draw_text(d, 88, y, k, font(30), A_(col, a * al))
        draw_text(d, 300, y, txt, font(27, "SemiBold"), A_(WHITE, a * al))
    draw_text(d, 80, y0 + 266, "battery", font(26, "SemiBold"), A_((170, 176, 186), a))
    soc_bar(d, 200, y0 + 266, 620, soc_at(t), a, GREEN)

def endcard(img, t):
    a = ease(59.9, 60.6, t)
    if a <= 0: return img
    dark = Image.new("RGBA", (W, H), (6, 7, 10, int(215 * a)))
    img = Image.alpha_composite(img, dark)
    d = ImageDraw.Draw(img)
    a2 = ease(60.1, 60.9, t); up = 20 * (1 - a2)
    if a2 > 0:
        fk = font(30, "Bold"); k = "EXPLAINER"; kw = text_w(k, fk)
        draw_text(d, 540 - kw / 2, 820 + up, k, fk, A_(GOLD, a2))
        ft = font(76)
        for i, ln in enumerate(("How electric", "cars work")):
            lw = text_w(ln, ft); draw_text(d, 540 - lw / 2, 910 + i * 92 + up, ln, ft, A_(WHITE, a2))
        d.line([(540 - 120, 1080 + up), (540 + 120, 1080 + up)], fill=A_(GOLD, a2), width=4)
        fs = font(32, "SemiBold"); s = "Battery · inverter · motor · gear"; sw = text_w(s, fs)
        draw_text(d, 540 - sw / 2, 1130 + up, s, fs, (205, 210, 218, int(235 * a2)))
    a3 = ease(60.6, 61.3, t)
    if a3 > 0:
        fb = font(32, "Bold"); txt = "Designere by Sajid Ahmed"; lw = text_w(txt, fb)
        draw_text(d, 540 - lw / 2, 1700, txt, fb, (235, 235, 240, int(230 * a3)))
        fs = font(22, "SemiBold"); s3 = "motion design & 3D explainer"; sw = text_w(s3, fs)
        draw_text(d, 540 - sw / 2, 1744, s3, fs, (160, 166, 176, int(200 * a3)))
    return img

GRAD = Image.new("RGBA", (W, H), (0, 0, 0, 0))
gd = ImageDraw.Draw(GRAD)
for y in range(0, 520):
    gd.line([(0, y), (W, y)], fill=(4, 5, 8, int(200 * (1 - y / 520) ** 1.2)))
for y in range(1480, H):
    gd.line([(0, y), (W, y)], fill=(4, 5, 8, int(170 * ((y - 1480) / 440) ** 1.5)))
PANELS = [(8.4, 16.5), (17.3, 24.85), (25.6, 32.45), (33.2, 38.75), (39.4, 45.35), (46.0, 55.6)]

def compose(rgb_bytes, f):
    t = f / 30.0
    A = anchors[min(f, len(anchors) - 1)]
    spd = A.get("spd", 0.0)
    base = Image.frombytes("RGB", (W, H), rgb_bytes).convert("RGBA")
    img = Image.alpha_composite(base, GRAD)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov); d._t = t
    caption(d, t)
    panel = any(a - .2 < t < b + .2 for a, b in PANELS)
    ymax = 1530 if panel else 1600
    for s in LABELS: label(d, t, A, s, ymax)
    battery_panel(d, t); inverter_panel(d, t, spd); motor_panel(d, t, spd); gear_panel(d, t, spd); regen_panel(d, t, spd); charge_panel(d, t)
    img = Image.alpha_composite(img, ov)
    img = endcard(img, t)
    return img.convert("RGB")

if __name__ == "__main__":
    first, n = int(sys.argv[1]), int(sys.argv[2])
    if len(sys.argv) > 3 and sys.argv[3] == "--png":
        raw = open(sys.argv[4], "rb").read(); compose(raw, first).save(sys.argv[5]); sys.exit()
    fsz = W * H * 3; inp, out = sys.stdin.buffer, sys.stdout.buffer
    for f in range(first, first + n):
        buf = inp.read(fsz)
        if len(buf) < fsz: sys.stderr.write(f"short read at {f}\n"); break
        out.write(compose(buf, f).tobytes())
