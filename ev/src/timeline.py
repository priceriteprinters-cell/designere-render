#!/usr/bin/env python3
"""Edit clock for the EV explainer: VO placement, section windows and the drive schedule.
Writes ../timeline.json and ../drive.txt (per frame: wheel angle [rad], speed s [0..1]).
Visual wheel speed = 2.6*s rad/s; shown road speed = 120*s km/h. Motor turns 9x the wheel (two 3:1 stages)."""
import json, os, numpy as np
from scipy.interpolate import PchipInterpolator
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30
vo = json.load(open(os.path.join(ROOT, "tts", "vo.json")))
D = [l["dur"] for l in vo["lines"]]
START = [0.40, 5.60, 7.60, 12.60, 16.90, 22.50, 25.30, 32.90, 39.10, 45.90, 50.90, 56.00]
assert len(START) == len(D)
for i in range(len(D) - 1):
    assert START[i] + D[i] + 0.2 <= START[i + 1], (i, START[i] + D[i], START[i + 1])
END = 62.5
NF = int(round(END * FPS))
SECT = [(1, 0.0, 7.2, "Hook"), (2, 7.2, 16.6, "Battery pack"), (3, 16.6, 24.9, "Inverter"),
        (4, 24.9, 32.5, "Electric motor"), (5, 32.5, 38.8, "Reduction gear"), (6, 38.8, 45.5, "Regenerative braking"),
        (7, 45.5, 55.6, "Charging"), (8, 55.6, END, "Close & end card")]
K = [(0.0, .45), (6.6, .45), (8.6, .15), (16.8, .15), (18.0, .18), (23.8, .80), (24.9, .55), (25.8, .10),
     (32.0, .10), (33.4, .35), (38.6, .60), (39.4, .58), (45.0, .0), (45.6, 0.0), (56.4, 0.0), (59.5, .40), (END, .45)]
t, s = zip(*K)
f = PchipInterpolator(t, s)
tt = np.arange(NF) / FPS
sp = np.clip(f(tt), 0, 1)
ang = np.cumsum(sp * 2.6 / FPS)
np.savetxt(os.path.join(ROOT, "drive.txt"), np.stack([ang, sp], 1), fmt="%.5f")
json.dump(dict(fps=FPS, end=END, frames=NF, vo_start=START, vo_dur=D,
               vo_text=[l["text"] for l in vo["lines"]], sections=SECT),
          open(os.path.join(ROOT, "timeline.json"), "w"), indent=1)
print("frames", NF, "max speed", sp.max())
