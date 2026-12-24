#!/usr/bin/env python3
"""overlay_run.py FIRST COUNT FRAMEDIR : reads FRAMEDIR/f_#####.png, bakes the 2D overlay (captions, leader-line labels,
panels, end card) and writes raw RGB24 WxH frames to stdout for ffmpeg."""
import sys, os
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import overlay as O
first, n, d = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
out = sys.stdout.buffer
for f in range(first, first + n):
    im = Image.open(os.path.join(d, f"f_{f:05d}.png")).convert("RGB")
    if im.size != (O.W, O.H): im = im.resize((O.W, O.H), Image.LANCZOS)
    out.write(O.compose(im.tobytes(), f).tobytes())
