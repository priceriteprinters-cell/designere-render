#!/usr/bin/env python3
"""Soundtrack for the EV explainer (same system as the car-engine film): Kokoro VO on the edit clock, synth BGM bed
ducked under the voice, EV SFX locked to the picture: motor whine whose pitch follows the drive schedule (drive.txt),
inverter hum, regen down-sweep, charge-plug clunks + charging hum, whooshes on section changes, UI ticks on labels,
end chime. Writes audio/mix_raw.wav (48 kHz stereo float)."""
import numpy as np, soundfile as sf, json, os
from scipy.signal import butter, sosfilt, resample_poly
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TL = json.load(open(os.path.join(ROOT, "timeline.json")))
SR = 48000; DUR = TL["end"]; N = int(SR * DUR)
rng = np.random.default_rng(11)
t = np.arange(N) / SR
dr = np.loadtxt(os.path.join(ROOT, "drive.txt"))
spd = np.interp(t, np.arange(len(dr)) / 30.0, dr[:, 1])
def win(a, b, r=.35): return np.clip((t - a) / r, 0, 1) * np.clip((b - t) / r, 0, 1)

# ---------- VO ----------
vo = np.zeros(N)
for i, st in enumerate(TL["vo_start"]):
    a, sr = sf.read(os.path.join(ROOT, "tts", f"l{i:02d}.wav"))
    a = resample_poly(a, SR, sr); s0 = int(st * SR); n = min(len(a), N - s0)
    vo[s0:s0 + n] += a[:n]
vo = sosfilt(butter(2, 80, "hp", fs=SR, output="sos"), vo)
vo /= np.max(np.abs(vo)) + 1e-9; vo *= 0.8

# ---------- BGM ----------
def saw(f, tt): return 2 * ((f * tt) % 1) - 1
bpm = 104; beat = 60 / bpm; bar = 4 * beat
prog = [[50, 57, 62, 65], [46, 53, 58, 62], [53, 57, 60, 65], [48, 55, 60, 64]]   # Dm  Bb  F  C
m2f = lambda m: 440 * 2 ** ((m - 69) / 12)
pad = np.zeros((N, 2))
for b in range(int(DUR / bar) + 1):
    s0 = int(b * bar * SR); n = min(int(bar * SR) + int(.4 * SR), N - s0)
    if n <= 0: break
    tt = np.arange(n) / SR; ch = prog[b % 4]; sig = np.zeros((n, 2))
    for m in ch:
        for dt, pan in ((-0.08, 0.3), (0.08, 0.7)):
            v = saw(m2f(m) * 2 ** (dt / 12), tt + rng.random()); sig[:, 0] += v * (1 - pan); sig[:, 1] += v * pan
    e = np.minimum(1, tt / .6) * np.minimum(1, (n / SR - tt) / .6)
    pad[s0:s0 + n] += sig * e[:, None] * .045
pad = np.stack([sosfilt(butter(2, 1300, "lp", fs=SR, output="sos"), pad[:, c]) for c in range(2)], 1)
arp = np.zeros((N, 2)); step = beat / 2
for i in range(int(DUR / step)):
    st = i * step; ch = prog[int(st / bar) % 4]
    m = ch[[0, 2, 1, 3, 2, 1, 3, 2][i % 8]] + 12; n = int(.33 * SR); s0 = int(st * SR)
    if s0 + n > N: break
    tt = np.arange(n) / SR
    v = (np.sin(2 * np.pi * m2f(m) * tt) + .3 * np.sin(4 * np.pi * m2f(m) * tt)) * np.exp(-tt * 9)
    pan = .5 + .3 * np.sin(i * .9); arp[s0:s0 + n, 0] += v * (1 - pan) * .05; arp[s0:s0 + n, 1] += v * pan * .05
bass = np.zeros(N)
for i in range(int(DUR / beat)):
    st = i * beat; ch = prog[int(st / bar) % 4]; s0 = int(st * SR); n = int(beat * .9 * SR)
    if s0 + n > N: break
    tt = np.arange(n) / SR; f = m2f(ch[0] - 12)
    bass[s0:s0 + n] += np.tanh(2 * np.sin(2 * np.pi * f * tt)) * np.exp(-tt * 3) * .06
perc = np.zeros(N)
for i in range(int(DUR / beat)):
    st = i * beat
    if st < 7.2 or st > 59.6 or (45.4 < st < 46.6): continue
    s0 = int(st * SR); n = int(.25 * SR); tt = np.arange(n) / SR
    perc[s0:s0 + n] += np.sin(2 * np.pi * (45 + 70 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 14) * .14
    h0 = int((st + beat / 2) * SR); hn = int(.05 * SR)
    if h0 + hn < N: perc[h0:h0 + hn] += rng.standard_normal(hn) * np.exp(-np.arange(hn) / SR * 90) * .022
bgm = pad + arp + (bass + perc)[:, None]
bgm *= np.clip(t / 1.5, 0, 1)[:, None]
bgm *= (1 - np.clip((t - 60.4) / 2.1, 0, 1) ** 1.5)[:, None]
w = int(.02 * SR); env = np.sqrt(np.convolve(vo ** 2, np.ones(w) / w, "same")); voiced = (env > .02).astype(float)
duck = np.zeros(N); g = 0; a_att = np.exp(-1 / (.06 * SR)); a_rel = np.exp(-1 / (.35 * SR))
for i in range(0, N, 48):
    tg = voiced[i]; g = tg + (g - tg) * (a_att ** 48 if tg > g else a_rel ** 48); duck[i:i + 48] = g
bgm *= (10 ** ((-11 * duck) / 20))[:, None]

# ---------- SFX ----------
sfx = np.zeros((N, 2))
def add(sig, st, pan=.5, g=1.0):
    s0 = int(st * SR)
    if s0 >= N: return
    n = min(len(sig), N - s0); sfx[s0:s0 + n, 0] += sig[:n] * (1 - pan) * g * 2; sfx[s0:s0 + n, 1] += sig[:n] * pan * g * 2
def whoosh(d=.7, lo=300, hi=3000):
    n = int(d * SR); tt = np.arange(n) / SR; x = rng.standard_normal(n); out = np.zeros(n); blk = 1200
    for s in range(0, n, blk):
        u = s / n; fc = lo * (hi / lo) ** np.sin(np.pi * u)
        out[s:s + blk] = sosfilt(butter(2, [max(50, fc * .6), min(SR / 2 - 100, fc * 1.4)], "bp", fs=SR, output="sos"), x[s:s + blk])
    return out * np.sin(np.pi * tt / d) ** 2 * .35
def shimmer(d=1.4):
    n = int(d * SR); tt = np.arange(n) / SR; o = np.zeros(n)
    for f in (1046.5, 1318.5, 1568, 2093): o += np.sin(2 * np.pi * f * tt + rng.random()) * np.exp(-tt * 3)
    return o * np.minimum(1, tt / .05) * .05
def click(f=1800):
    n = int(.08 * SR); tt = np.arange(n) / SR
    return (np.sin(2 * np.pi * f * tt) * np.exp(-tt * 70) + rng.standard_normal(n) * np.exp(-tt * 200) * .3) * .3
def thump(g=1.0, dur=.22):
    n = int(dur * SR); tt = np.arange(n) / SR
    body = np.sin(2 * np.pi * (52 + 60 * np.exp(-tt * 40)) * tt) * np.exp(-tt * 18)
    nz = sosfilt(butter(2, [80, 900], "bp", fs=SR, output="sos"), rng.standard_normal(n)) * np.exp(-tt * 35) * .5
    return (body + nz) * g * .35
def crack():
    n = int(.12 * SR); tt = np.arange(n) / SR
    return sosfilt(butter(2, 2500, "hp", fs=SR, output="sos"), rng.standard_normal(n)) * np.exp(-tt * 60) * .5
def whoomp(d=1.2):
    n = int(d * SR); tt = np.arange(n) / SR
    x = sosfilt(butter(2, [60, 700], "bp", fs=SR, output="sos"), rng.standard_normal(n))
    return x * np.minimum(1, tt / .02) * np.exp(-tt * 3.2) * .9 + np.sin(2 * np.pi * 48 * tt) * np.exp(-tt * 4) * .5
def hiss(d=.8):
    n = int(d * SR); tt = np.arange(n) / SR
    x = sosfilt(butter(2, [3000, 11000], "bp", fs=SR, output="sos"), rng.standard_normal(n))
    return x * np.minimum(1, tt / .03) * np.minimum(1, (d - tt) / .2) * .25
def chime():
    n = int(2.2 * SR); tt = np.arange(n) / SR
    o = sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * k) for f, k in ((587.3, 2), (880, 2.6), (1174.7, 3.5)))
    return o * np.minimum(1, tt / .01) * .07
def clunk():
    n = int(.25 * SR); tt = np.arange(n) / SR
    return (np.sin(2 * np.pi * (90 + 120 * np.exp(-tt * 50)) * tt) * np.exp(-tt * 22) + sosfilt(butter(2, [400, 3000], "bp", fs=SR, output="sos"), rng.standard_normal(n)) * np.exp(-tt * 60) * .4) * .5
for st in (7.2, 16.6, 24.9, 32.5, 38.8, 45.5, 50.75, 55.6):
    add(whoosh(.75), st - .3, .5)
add(shimmer(), 5.4, .5)
for st in (8.3, 9.5, 13.0, 17.3, 18.5, 19.7, 25.8, 26.6, 28.0, 29.2, 33.5, 34.3, 35.6, 39.7, 40.7, 41.7, 46.3, 46.9, 47.9, 51.3, 52.1):
    add(click(2600) * .4, st, .5)
# motor whine: electrical frequency follows speed (scaled into a pleasant register) + inverter switching tone
regen = win(39.4, 45.2, .5)
f1 = 180 + 900 * spd
ph = 2 * np.pi * np.cumsum(f1) / SR
whine = (np.sin(ph) * .6 + np.sin(2 * ph) * .25 + np.sin(3.02 * ph) * .12)
drive_env = np.clip(spd / .2, 0, 1) * (.35 + .65 * spd)
quiet = 1 - .6 * win(25.4, 32.3, .6)            # softer during the slow-motion motor close-up
whine *= drive_env * quiet * .05 * (1 + .6 * regen)
hum = np.sin(2 * np.pi * 100 * t) * .012 * np.clip(spd / .1, 0, 1) + sosfilt(butter(2, [7800, 8400], "bp", fs=SR, output="sos"), rng.standard_normal(N)) * .01 * drive_env
road = sosfilt(butter(2, [60, 500], "bp", fs=SR, output="sos"), rng.standard_normal(N)) * .05 * spd
mot = whine + hum + road
mot *= np.clip(t / 1.0, 0, 1) * (1 - np.clip((t - 60.0) / 2.0, 0, 1))
sfx[:, 0] += mot; sfx[:, 1] += mot
# slow-motion motor close-up: soft magnetic pulses as the field steps round (one per stator tooth)
an = np.interp(t, np.arange(len(dr)) / 30.0, dr[:, 0]) * 9
k = np.floor(an / (2 * np.pi / 6)); idx = np.where(np.diff(k) != 0)[0]
for j in idx:
    ts = j / SR
    if 25.6 < ts < 32.2:
        n = int(.12 * SR); tt = np.arange(n) / SR
        add(np.sin(2 * np.pi * 220 * tt) * np.exp(-tt * 30) * .18, ts, .5)
# charging: plug-in clunks, AC hum, DC fast-charge fan + contactor click
add(clunk(), 46.0, .45); add(clunk() * .8, 50.9, .45); add(click(1200) * .8, 51.3, .5)
ac = np.sin(2 * np.pi * 50 * t) * .02 + np.sin(2 * np.pi * 150 * t) * .008
sfx[:, 0] += ac * win(46.2, 50.7, .4); sfx[:, 1] += ac * win(46.2, 50.7, .4)
fan = sosfilt(butter(2, [300, 2400], "bp", fs=SR, output="sos"), rng.standard_normal(N)) * .05 * win(51.0, 55.5, .5)
sfx[:, 0] += fan; sfx[:, 1] += fan
add(chime(), 60.0, .5)
sfx = np.stack([sosfilt(butter(2, 35, "hp", fs=SR, output="sos"), sfx[:, c]) for c in range(2)], 1)
sfx *= (10 ** ((-6 * duck) / 20))[:, None]

mix = bgm * .55 + sfx * .55 + np.stack([vo, vo], 1)
mix *= 0.5 / (np.max(np.abs(mix)) + 1e-9)
fo = int(.05 * SR); mix[-fo:] *= np.linspace(1, 0, fo)[:, None]
os.makedirs(os.path.join(ROOT, "audio"), exist_ok=True)
sf.write(os.path.join(ROOT, "audio", "mix_raw.wav"), mix, SR, subtype="FLOAT")
print("ok", mix.shape, DUR)
