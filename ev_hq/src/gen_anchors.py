#!/usr/bin/env python3
"""Projects the label anchor points through the same camera path scene.py uses -> anchors.jsonl (one JSON per frame)."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
from common import B, vadd, along
W = int(os.environ.get("WIDTH", 1080)); H = int(os.environ.get("HEIGHT", 1920))
MX, MY = C.MX, C.MY
def post_x(f, x0, fref): return x0 - (C.ang_at(f) - C.ang_at(fref)) * C.WR
out = open(os.path.join(C.ROOT, "anchors.jsonl"), "w")
for f in range(C.NF):
    t = f / C.FPS; fa = C.field_angle(f)
    P = {
        "pack": B(.55, C.PY1, C.PZ), "module": B(.30, C.PY1 + .0, .33), "cell": B(-.05, C.PY0 + .134, .50), "packC": B(.15, C.PY1, 0),
        "dcbus": B(*along(C.cDC(.30), .55)), "inverter": B(*vadd(C.INV, (0, .10, .18))), "igbt": B(*vadd(C.INV, (.0, .05, .06))),
        "phase": B(*along(C.cPh(2), .45)), "motor": B(MX, MY + .19, .30),
        "stator": B(MX + .15 * math.cos(2.4), MY + .15 * math.sin(2.4), .335),
        "coil": B(MX + .112 * math.cos(-.5), MY + .112 * math.sin(-.5), .365),
        "rotor": B(MX + .05 * math.cos(fa + 2.4), MY + .05 * math.sin(fa + 2.4), .336),
        "fieldTip": B(MX + .13 * math.cos(fa), MY + .13 * math.sin(fa), .372),
        "pinion": B(MX, MY + .05, -.02), "gearInt": B(C.IX1, MY + .16, -.02), "gearFinal": B(C.FX, MY + .20, -.10),
        "axle": B(C.FX, MY, -.45), "axleL": B(C.FX, MY, .45),
        "wheelR": B(C.AXR, C.WR, C.TRK + .1), "wheelRR": B(C.AXR, C.WR, -C.TRK - .1), "wheelF": B(C.AXF, C.WR, C.TRK + .1),
        "obc": B(*vadd(C.OBCC, (0, .06, .0))), "port": B(*C.PORT),
        "dcfast": B(*along(C.cPortPack(), .5)), "obcpack": B(*along(C.cObcPack(), .5)),
        "car": B(0, 1.2, 0), "carTop": B(0, 1.47, 0),
    }
    ac = B(*C.ACPOST); dc = B(*C.DCPOST)
    P["acpost"] = (post_x(f, ac[0], int(48 * C.FPS)) + .07, ac[1], 1.20)
    P["dcpost"] = (post_x(f, dc[0], int(53 * C.FPS)) + .23, dc[1], 1.30)
    P["cableExt"] = (mix_ := None) or ((P["acpost"][0] + B(*C.PORT)[0]) / 2, (ac[1] + B(*C.PORT)[1]) / 2, .25)
    a = {"t": round(t, 4), "ang": round(C.ang_at(f), 4), "spd": round(C.spd_at(f), 4), "rotorAng": round(C.rotor_angle(f), 4), "field": round(fa, 4)}
    for k, p in P.items():
        x, y, z = C.project(p, f, W, H); a[k] = [round(x, 1), round(y, 1), round(z, 3)]
    a["focal"] = round(.5 * W / math.tan(math.radians(40) / 2), 1)
    out.write(json.dumps(a, separators=(",", ":")) + "\n")
out.close(); print("anchors", C.NF)
