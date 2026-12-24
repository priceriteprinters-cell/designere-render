#!/usr/bin/env python3
"""compare.py A.png B.png : PSNR + mean/max abs diff (8-bit RGB)."""
import sys, math
import numpy as np
from PIL import Image
a = np.asarray(Image.open(sys.argv[1]).convert("RGB"), dtype=np.float64)
b = np.asarray(Image.open(sys.argv[2]).convert("RGB"), dtype=np.float64)
assert a.shape == b.shape, (a.shape, b.shape)
d = np.abs(a - b); mse = (d ** 2).mean()
psnr = 99.0 if mse == 0 else 10 * math.log10(255 ** 2 / mse)
print(f"COMPARE {sys.argv[1]} vs {sys.argv[2]}: size {a.shape[1]}x{a.shape[0]} PSNR {psnr:.2f} dB, mean|d| {d.mean():.3f}, "
      f"p99|d| {np.percentile(d, 99):.1f}, max|d| {d.max():.0f}, mean A {a.mean():.1f} B {b.mean():.1f}")
