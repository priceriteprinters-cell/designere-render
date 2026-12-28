#!/usr/bin/env python3
"""Sound design for the 3D sting: whoosh (D turning in), impact (D lands, frame 56 = 1.867 s), shimmer (light sweep,
frames 102-138), a soft low pad under it. 48 kHz stereo float WAV, 5.0 s. Loudness to -14 LUFS is done by ffmpeg."""
import numpy as np, wave, sys
SR = 48000; DUR = 5.0; N = int(SR * DUR)
t = np.arange(N) / SR
rng = np.random.default_rng(7)
L = np.zeros(N); R = np.zeros(N)

def env(t0, a, d, shape=2.0):
    e = np.zeros(N); x = t - t0
    up = (x >= 0) & (x < a); e[up] = (x[up] / a) ** 1.5
    dn = x >= a; e[dn] = np.exp(-(x[dn] - a) / d * shape)
    return e

def onepole_lp(x, fc):
    # time-varying one-pole lowpass, fc array (Hz)
    y = np.zeros_like(x); a = np.exp(-2 * np.pi * fc / SR); s = 0.0
    for i in range(len(x)):
        s = (1 - a[i]) * x[i] + a[i] * s; y[i] = s
    return y

# whoosh: noise through a lowpass sweeping up then down, panned right->centre (the D turns from the right)
n = rng.standard_normal(N)
x = np.clip((t - 0.0) / 1.5, 0, 1)
fc = 300 + 5200 * np.sin(np.pi * x) ** 2
w = onepole_lp(n, fc) - onepole_lp(n, fc * 0.25)
we = np.sin(np.pi * np.clip(t / 1.55, 0, 1)) ** 2
w *= we * 0.9
pan = np.clip(1 - t / 1.5, 0, 1) * 0.5
L += w * (1 - pan); R += w * (1 + pan) * 0.9

# impact at 1.867 s: sub thump (pitch drop 90->42 Hz) + click + short filtered noise + a metallic ring (gold)
ti = 56 / 30
x = t - ti; m = x >= 0
f = 42 + 48 * np.exp(-np.clip(x, 0, None) * 18)
ph = 2 * np.pi * np.cumsum(f) / SR
thump = np.sin(ph) * env(ti, 0.004, 0.55, 3) * 1.1
click = onepole_lp(rng.standard_normal(N), np.full(N, 3500.0)) * env(ti, 0.001, 0.03, 3) * 1.4
ring = np.zeros(N)
for k, (fr, amp) in enumerate([(523.3, 0.16), (1318.5, 0.10), (2093.0, 0.07), (3136.0, 0.05)]):
    ring += amp * np.sin(2 * np.pi * fr * x + k) * env(ti, 0.002, 1.4 - 0.25 * k, 2.2)
ring[~m] = 0
L += thump + click + ring * 0.9; R += thump + click * 0.9 + ring

# shimmer 3.4-4.8 s: a cloud of tiny high bell partials, sweeping left->right with the light
ts0, ts1 = 102 / 30, 138 / 30
for i in range(70):
    st = ts0 + (ts1 - ts0) * (i / 70) + rng.uniform(-0.05, 0.05)
    fr = rng.choice([1760, 2093, 2349, 2637, 3136, 3520, 4186, 4699]) * rng.uniform(0.997, 1.003)
    e = env(st, 0.003, 0.45, 2.5)
    s = 0.035 * np.sin(2 * np.pi * fr * (t - st)) * e
    p = (st - ts0) / (ts1 - ts0)
    L += s * (1.2 - p); R += s * (0.2 + p)
air = onepole_lp(rng.standard_normal(N), np.full(N, 9000.0)) - onepole_lp(rng.standard_normal(N), np.full(N, 4000.0))
airE = np.sin(np.pi * np.clip((t - ts0 + 0.1) / (ts1 - ts0 + 0.5), 0, 1)) ** 2 * 0.12
L += air * airE; R += air * airE

# a low warm pad, fading in and out, so the tail isn't dry
pad = sum(np.sin(2 * np.pi * fr * t + k) for k, fr in enumerate([55, 82.4, 110, 164.8])) * 0.03
padE = np.clip(t / 1.5, 0, 1) * np.clip((DUR - t) / 0.8, 0, 1)
L += pad * padE; R += pad * padE

st = np.stack([L, R], 1)
st /= np.abs(st).max() * 1.12
out = sys.argv[1] if len(sys.argv) > 1 else "sfx.wav"
pcm = (st * 32767).astype("<i2")
with wave.open(out, "wb") as wv:
    wv.setnchannels(2); wv.setsampwidth(2); wv.setframerate(SR); wv.writeframes(pcm.tobytes())
print("wrote", out)
