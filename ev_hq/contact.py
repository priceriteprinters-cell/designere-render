#!/usr/bin/env python3
"""contact.py VIDEO OUT.png [N=16] : N evenly spaced frames, 4 per row, with timestamps."""
import subprocess, sys, json
from PIL import Image, ImageDraw
v, out = sys.argv[1], sys.argv[2]; n = int(sys.argv[3]) if len(sys.argv) > 3 else 16
dur = float(json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", v]))["format"]["duration"])
tw, th = 270, 480; cols = 4; rows = (n + cols - 1) // cols
S = Image.new("RGB", (cols * tw, rows * (th + 22)), (20, 20, 24)); d = ImageDraw.Draw(S)
for i in range(n):
    t = (i + .5) * dur / n
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", v, "-frames:v", "1", "-vf", f"scale={tw}:{th}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    im = Image.frombytes("RGB", (tw, th), raw); x, y = (i % cols) * tw, (i // cols) * (th + 22)
    S.paste(im, (x, y + 22)); d.text((x + 6, y + 5), f"{t:5.1f}s", fill=(230, 230, 230))
S.save(out); print(out)
