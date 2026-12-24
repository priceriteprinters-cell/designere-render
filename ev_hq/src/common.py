"""Shared clock for the HQ EV explainer: timeline windows, drive schedule, camera path and layout.
Pure Python (math only) so it runs both inside Blender and in plain python3 (anchors).
Layout coordinates are written in the original film's frame (x = length, front +x; y = up; z = lateral)
and mapped to Blender (Z up) with B(x, y, z) = (x, -z, y)."""
import math, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30
NF = 1875

def B(x, y, z): return (x, -z, y)

def sat(x): return min(1.0, max(0.0, x))
def mix(a, b, u): return a + (b - a) * u
def ease(a, b, t):
    if b == a: return 1.0 if t >= a else 0.0
    u = sat((t - a) / (b - a)); return u * u * (3 - 2 * u)
def win(t, a, b, r=.35): return ease(a, a + r, t) * (1 - ease(b - r, b, t))
def curve(u): return u * u * (3 - 2 * u)

# ---- drive schedule (wheel angle, speed) from drive.txt ----
_D = None
def drive():
    global _D
    if _D is None:
        _D = [tuple(map(float, l.split())) for l in open(os.path.join(ROOT, "drive.txt"))]
    return _D
def ang_at(f): d = drive(); return d[min(max(f, 0), len(d) - 1)][0]
def spd_at(f): d = drive(); return d[min(max(f, 0), len(d) - 1)][1]

# ---- layout (original film frame) ----
WR = .34; AXF = 1.45; AXR = -1.45; TRK = .80
MX, MY = -0.95, .34
IX1, FX = -1.17, -1.45
PX0, PX1, PZ, PY0, PY1 = -0.72, 1.02, .66, .125, .28
INV = (-0.95, .555, .18)
OBCC = (-1.78, .50, .42)
PORT = (-1.90, .84, .855)
ACPOST = (-3.90, 0.0, 1.25)
DCPOST = (-4.10, 0.0, 1.45)

def vadd(a, b): return tuple(x + y for x, y in zip(a, b))
def vsub(a, b): return tuple(x - y for x, y in zip(a, b))
def vmul(a, s): return tuple(x * s for x in a)
def vlen(a): return math.sqrt(sum(x * x for x in a))
def vunit(a): l = vlen(a) or 1e-9; return tuple(x / l for x in a)
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def bez(a, b, c, d, u):
    v = 1 - u
    return tuple(v * v * v * a[i] + 3 * v * v * u * b[i] + 3 * v * u * u * c[i] + u * u * u * d[i] for i in range(3))
def bez_pts(a, b, c, d, n=24): return [bez(a, b, c, d, i / n) for i in range(n + 1)]
def along(P, u):
    tot = sum(vlen(vsub(P[i], P[i - 1])) for i in range(1, len(P)))
    s = sat(u) * tot
    for i in range(1, len(P)):
        l = vlen(vsub(P[i], P[i - 1]))
        if s <= l or i == len(P) - 1:
            k = sat(s / max(l, 1e-6)); return tuple(mix(P[i - 1][j], P[i][j], k) for j in range(3))
        s -= l
    return P[-1]

# cable / energy routes (original frame)
def cDC(z): return bez_pts((PX0 - .02, .24, z), (PX0 - .14, .30, z), (-0.70, .60, z), (-0.75, .60, z))
def cPh(k):
    z = .08 + .10 * k
    return bez_pts((-1.15, .60, z), (-1.32, .60, z), (-1.30, .38, z), (-1.125, .38, z))
def cPortObc(): return bez_pts(PORT, vadd(PORT, (.02, -.14, -.22)), (-1.80, .62, .62), vadd(OBCC, (0, .05, .13)))
def _chain(*segs):
    out = []
    for sg in segs: out += sg if not out else sg[1:]
    return out
# charging cables run along the far side (behind the drive unit) so they never cross the motor close-up
def cObcPack(): return _chain(bez_pts(vadd(OBCC, (.14, .02, .0)), (-1.55, .62, .30), (-1.45, .74, -.20), (-1.25, .74, -.38), 16),
                              bez_pts((-1.25, .74, -.38), (-1.0, .74, -.38), (-.80, .40, -.38), (PX0 - .02, .24, -.38), 16))
def cPortPack(): return _chain(bez_pts(PORT, (-1.86, .84, .55), (-1.62, .80, .05), (-1.40, .80, -.46), 16),
                               bez_pts((-1.40, .80, -.46), (-1.05, .80, -.46), (-.80, .40, -.46), (PX0 - .02, .24, -.46), 16))

# ---- section windows (seconds) ----
def xray_at(t):   # 0 = painted body, 1 = x-ray body
    return ease(5.3, 7.3, t) * (1 - ease(58.0, 59.6, t))
def fdrive_at(t): return min(1.0, win(t, 1.2, 7.0, .6) + win(t, 9.6, 38.9, .5) + win(t, 56.6, 62.5, .6))
def fregen_at(t): return win(t, 39.4, 45.2, .5)
def fac_at(t): return win(t, 46.6, 50.5, .4)
def fdc_at(t): return win(t, 51.6, 55.6, .4)
def fieldvis_at(t): return win(t, 25.2, 32.6, .6)
def soc_at(t): return .62 + .02 * ease(39.6, 45.0, t) + .06 * ease(46.4, 50.6, t) + .16 * ease(51.2, 55.3, t)
def chargers_on(t): return 44.6 <= t <= 57.4
# plug travel 0 = in holster, 1 = in the port
def acplug_at(t): return ease(45.5, 46.5, t) * (1 - ease(50.2, 50.9, t))
def dcplug_at(t): return ease(50.9, 51.7, t) * (1 - ease(56.0, 56.9, t))

def rotor_angle(f): return -9 * ang_at(f)
def field_angle(f):
    t = f / FPS
    return rotor_angle(f) + (.55 if fregen_at(t) > .5 else -.55)

# ---- camera path ----
KEYS = [
 (0.0, 40, 9, 7.6, .0, .60, .0, 40),
 (4.4, 26, 11, 7.0, .0, .60, .0, 40),
 (7.4, 12, 30, 6.4, .15, .40, .0, 40),
 (11.6, -10, 44, 4.6, .20, .24, .10, 40),
 (15.6, -30, 38, 4.2, -.30, .28, .15, 40),
 (19.0, -56, 26, 2.9, -.90, .56, .18, 40),
 (24.2, -40, 20, 2.8, -.92, .50, .18, 40),
 (25.8, 2, 9, 1.50, MX, .34, .18, 40),
 (31.8, 8, 11, 1.38, MX, .34, .18, 40),
 (33.8, -138, 34, 2.5, -1.18, .36, -.06, 40),
 (38.4, -120, 28, 2.9, -1.15, .38, -.10, 40),
 (40.4, -34, 26, 5.2, -.40, .42, .0, 40),
 (44.8, -16, 24, 5.6, -.30, .42, .0, 40),
 (46.8, -36, 18, 6.0, -2.45, .70, .95, 40),
 (50.4, -30, 20, 6.3, -2.40, .78, 1.00, 40),
 (54.8, -24, 22, 6.6, -2.20, .72, 1.00, 40),
 (57.6, 34, 12, 6.6, .0, .62, .0, 40),
 (62.6, 46, 10, 7.4, .0, .62, .0, 40),
]
def _crom(a, b, c, d, u): return .5 * (2 * b + (-a + c) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (-a + 3 * b - 3 * c + d) * u * u * u)
def cam_key(t):
    n = len(KEYS); i = 0
    while i < n - 2 and t > KEYS[i + 1][0]: i += 1
    u = sat((t - KEYS[i][0]) / (KEYS[i + 1][0] - KEYS[i][0]))
    u = mix(u, curve(u), .55)
    a, b, c, d = KEYS[max(0, i - 1)], KEYS[i], KEYS[i + 1], KEYS[min(n - 1, i + 2)]
    k = [_crom(a[j], b[j], c[j], d[j], u) for j in range(8)]
    k[3] = max(k[3], 1.2); k[2] = min(max(k[2], 2.0), 60.0)
    return k
def camera(f):
    """returns eye (Blender), aim (Blender), horizontal fov (deg), focus distance"""
    t = f / FPS
    _, yaw, pitch, dist, ax, ay, az, fov = cam_key(t)
    yw, pt = math.radians(yaw), math.radians(pitch)
    aim = (ax, ay, az)
    eye = vadd(aim, vmul((math.sin(yw) * math.cos(pt), math.sin(pt), math.cos(yw) * math.cos(pt)), dist))
    return B(*eye), B(*aim), fov, dist
def cam_basis(eye, aim):
    fwd = vunit(vsub(aim, eye)); up0 = (0, 0, 1)
    right = vunit(cross(fwd, up0)); up = cross(right, fwd)
    return right, up, fwd
def project(p, f, W=1080, H=1920):
    eye, aim, fov, _ = camera(f)
    r, u, fw = cam_basis(eye, aim)
    d = vsub(p, eye); x, y, z = dot(d, r), dot(d, u), dot(d, fw)
    foc = .5 * W / math.tan(math.radians(fov) / 2)
    if z <= 1e-4: return (0.0, 0.0, -1.0)
    return (.5 * W + foc * x / z, .5 * H - foc * y / z, z)
