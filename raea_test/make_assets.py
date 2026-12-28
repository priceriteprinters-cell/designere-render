#!/usr/bin/env python3
"""Build the 3D assets for the Designere 3D sting (run once, offline; outputs committed to raea_test/media/).

d_mark.glb       : thick D with a play-triangle cut through it, rounded bevel on front and back, analytic smooth normals.
d_mark_mirror.glb: the same mesh (mirrored copy is done by transform in the scene; kept for clarity not needed)
designere.glb    : "Designere" in Playfair Display (wght 600), extruded with a rounded (minkowski) bevel.
Units: metres. Y up, Z toward the camera. Both meshes centred on x; D centred on (0,0,0).
"""
import math, sys, numpy as np
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union
from shapely import affinity
import mapbox_earcut as earcut
import trimesh

OUT = sys.argv[1] if len(sys.argv) > 1 else "."

# ---------------------------------------------------------------- the D
H = 1.2            # height
HALF_DEPTH = 0.16  # extrusion half depth (0.32 thick)
R = 0.055          # bevel radius
NB = 10            # bevel segments


def d_outline():
    cx = -0.1
    bowl = Point(cx, 0).buffer(0.6, quad_segs=256)
    bowl = bowl.intersection(box(cx, -0.7, 1.0, 0.7))
    stem = box(-0.52, -0.6, cx + 1e-6, 0.6)
    d = unary_union([bowl, stem])
    d = d.buffer(-0.09, quad_segs=64).buffer(0.09, quad_segs=64)      # round the left corners
    tri = Polygon([(-0.20, 0.29), (-0.20, -0.29), (0.30, 0.0)])
    d = d.difference(tri)
    d = d.buffer(0.045, quad_segs=64).buffer(-0.045, quad_segs=64)    # round the triangle's corners
    return d.simplify(0.0004)


def resample(coords, step):
    p = np.array(coords[:-1])
    seg = np.roll(p, -1, 0) - p
    L = np.linalg.norm(seg, axis=1)
    cum = np.concatenate([[0], np.cumsum(L)])
    total = cum[-1]
    n = max(16, int(total / step))
    t = np.linspace(0, total, n, endpoint=False)
    idx = np.searchsorted(cum, t, side="right") - 1
    f = (t - cum[idx]) / np.maximum(L[idx], 1e-12)
    return p[idx] + seg[idx] * f[:, None]


def ring_normals(p, ccw):
    # outward normal of the solid at each vertex: for the outer ring (CCW) outward is right-of-travel
    t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    n = np.stack([t[:, 1], -t[:, 0]], 1)  # right normal
    if not ccw:
        n = -n
    # light smoothing so normals don't flicker on resampled arcs
    for _ in range(2):
        n = (np.roll(n, 1, 0) + 2 * n + np.roll(n, -1, 0))
        n /= np.linalg.norm(n, axis=1)[:, None]
    return n


def bevel_extrude(poly, half_depth, r, nb, step=0.004):
    from shapely.geometry.polygon import orient
    poly = orient(poly, 1.0)  # exterior CCW, holes CW
    rings = [np.array(poly.exterior.coords)] + [np.array(h.coords) for h in poly.interiors]
    V, N, F = [], [], []
    cap_rings_front, cap_rings_back = [], []
    for k, rc in enumerate(rings):
        p = resample(rc, step)
        # outward normal of the solid: exterior ring is CCW -> right normal points out; holes are CW -> right normal points
        # out of the solid too (into the hole). ring_normals with ccw=True gives right normal for both.
        n = ring_normals(p, True)
        m = len(p)
        # profile: list of (inset, z, nxy, nz) from back cap edge to front cap edge
        prof = []
        for i in range(nb + 1):  # back bevel: phi from pi/2 (cap) down to 0 (wall)
            phi = math.pi / 2 * (1 - i / nb)
            prof.append((r * (1 - math.cos(phi)), -(half_depth - r) - r * math.sin(phi), math.cos(phi), -math.sin(phi)))
        for i in range(nb + 1):  # front bevel: phi 0 (wall) .. pi/2 (cap)
            phi = math.pi / 2 * i / nb
            prof.append((r * (1 - math.cos(phi)), (half_depth - r) + r * math.sin(phi), math.cos(phi), math.sin(phi)))
        base = len(V)
        for (ins, z, a, b) in prof:
            for j in range(m):
                q = p[j] - n[j] * ins
                V.append((q[0], q[1], z)); N.append((n[j][0] * a, n[j][1] * a, b))
        rows = len(prof)
        for i in range(rows - 1):
            for j in range(m):
                a0 = base + i * m + j; a1 = base + i * m + (j + 1) % m
                b0 = a0 + m; b1 = a1 + m
                F.append((a0, a1, b1)); F.append((a0, b1, b0))
        back = p - n * r
        cap_rings_back.append(back); cap_rings_front.append(back)
    V = np.array(V); N = np.array(N); F = np.array(F)
    # caps (front z=+hd, back z=-hd) via earcut on the inset rings
    verts2d = np.concatenate(cap_rings_front)
    ends = np.cumsum([len(r_) for r_ in cap_rings_front]).astype(np.uint32)
    tris = earcut.triangulate_float64(verts2d, ends).reshape(-1, 3)
    out_V = [V]; out_N = [N]; out_F = [F]
    for z, nz, flip in ((half_depth, 1.0, False), (-half_depth, -1.0, True)):
        b = sum(len(x) for x in out_V)
        vv = np.column_stack([verts2d, np.full(len(verts2d), z)])
        out_V.append(vv); out_N.append(np.tile([0, 0, nz], (len(vv), 1)))
        t = tris[:, ::-1] if flip else tris
        out_F.append(t + b)
    nside = len(F)
    V = np.concatenate(out_V); N = np.concatenate(out_N); F = np.concatenate(out_F)
    return V, F, N, nside


def fix_winding(V, F, N):
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(b - a, c - a)
    vn = N[F].mean(1)
    bad = (fn * vn).sum(1) < 0
    F = F.copy(); F[bad] = F[bad][:, ::-1]
    m2 = trimesh.Trimesh(V, F, vertex_normals=N, process=False)
    return m2, int(bad.sum())


d = d_outline()
dm = bevel_extrude(d, HALF_DEPTH, R, NB)
V_, F_, N_, NSIDE = dm
dm, nbad = fix_winding(V_, F_, N_)
print("D: verts", len(dm.vertices), "faces", len(dm.faces), "flipped", nbad, "bounds", dm.bounds.round(3).tolist())
# glTF wants PBR material; give a placeholder gold so the file is self-describing

def two_part_glb(V, F, N, nside, path, mirror=False):
    """sides+bevels as material "Bevel", the flat front/back caps as material "Face" (so each can take its own finish)"""
    if mirror:
        V = V.copy(); V[:, 1] *= -1; N = N.copy(); N[:, 1] *= -1; F = F[:, ::-1]
    sc = trimesh.Scene()
    for name, ff, rough in (("Bevel", F[:nside], 0.08), ("Face", F[nside:], 0.3)):
        used = np.unique(ff); remap = -np.ones(len(V), int); remap[used] = np.arange(len(used))
        m = trimesh.Trimesh(V[used], remap[ff], process=False)
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
            name=name, baseColorFactor=[255, 214, 140, 255], metallicFactor=1.0, roughnessFactor=rough))
        m.vertex_normals = N[used]
        sc.add_geometry(m, node_name="D_" + name, geom_name="D_" + name)
    sc.export(path)

two_part_glb(dm.vertices.view(np.ndarray), dm.faces.view(np.ndarray), N_, NSIDE, f"{OUT}/d_mark.glb")
two_part_glb(dm.vertices.view(np.ndarray), dm.faces.view(np.ndarray), N_, NSIDE, f"{OUT}/d_mark_mirror.glb", mirror=True)

# ---------------------------------------------------------------- the word
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.recordingPen import DecomposingRecordingPen
import manifold3d as mf

font = TTFont(sys.argv[2] if len(sys.argv) > 2 else "playfair.ttf")
if "fvar" in font:
    font = instancer.instantiateVariableFont(font, {"wght": 600})
gs = font.getGlyphSet(); cmap = font.getBestCmap(); upm = font["head"].unitsPerEm
hmtx = font["hmtx"]


def glyph_contours(gname, x0):
    pen = DecomposingRecordingPen(gs); gs[gname].draw(pen)
    contours, cur = [], []
    def q(p0, p1, p2, n=10):
        return [((1-t)**2*p0[0]+2*(1-t)*t*p1[0]+t*t*p2[0], (1-t)**2*p0[1]+2*(1-t)*t*p1[1]+t*t*p2[1]) for t in np.linspace(0, 1, n)[1:]]
    def c3(p0, p1, p2, p3, n=12):
        return [(((1-t)**3)*p0[0]+3*(1-t)**2*t*p1[0]+3*(1-t)*t*t*p2[0]+t**3*p3[0], ((1-t)**3)*p0[1]+3*(1-t)**2*t*p1[1]+3*(1-t)*t*t*p2[1]+t**3*p3[1]) for t in np.linspace(0, 1, n)[1:]]
    for op, args in pen.value:
        if op == "moveTo": cur = [args[0]]
        elif op == "lineTo": cur.append(args[0])
        elif op == "qCurveTo":
            pts = list(args); p0 = cur[-1]
            # TrueType implied on-curve points
            offs, on = pts[:-1], pts[-1]
            for i, c in enumerate(offs):
                nxt = on if i == len(offs) - 1 else ((c[0] + offs[i+1][0]) / 2, (c[1] + offs[i+1][1]) / 2)
                cur += q(p0, c, nxt); p0 = nxt
        elif op == "curveTo":
            p1, p2, p3 = args; cur += c3(cur[-1], p1, p2, p3)
        elif op in ("closePath", "endPath"):
            if len(cur) > 2: contours.append([((x + x0) / upm, y / upm) for x, y in cur])
            cur = []
    return contours

TEXT = "Designere"; TRACK = 0.02 * upm
TD = 0.09   # depth
C = 0.012   # bevel radius
# total width first, to centre the word
x = 0; adv = []
for ch in TEXT:
    g = cmap[ord(ch)]; adv.append(x); x += hmtx[g][0] + TRACK
width = (x - TRACK) / upm
letters = []
import json
for i, ch in enumerate(TEXT):
    g = cmap[ord(ch)]
    cont = glyph_contours(g, 0)
    cs = mf.CrossSection([np.array(c[::-1]) for c in cont])
    (x0, y0, x1, y1) = cs.bounds()
    cx = (x0 + x1) / 2
    cs = cs.translate((-cx, 0))  # each letter's origin: its own horizontal centre, on the baseline
    core = cs.offset(-C, mf.JoinType.Round, 2.0, 24).extrude(TD - 2 * C).translate((0, 0, -(TD - 2 * C) / 2))
    mesh = core.minkowski_sum(mf.Manifold.sphere(C, 12)).to_mesh()
    lm = trimesh.Trimesh(np.array(mesh.vert_properties)[:, :3], np.array(mesh.tri_verts), process=True)
    lm = trimesh.graph.smooth_shade(lm, angle=math.radians(40))
    for mirror in (False, True):
        m = lm.copy()
        if mirror:
            v = m.vertices.copy(); v[:, 1] *= -1; nn = m.vertex_normals.copy(); nn[:, 1] *= -1
            m = trimesh.Trimesh(v, m.faces[:, ::-1], vertex_normals=nn, process=False)
        nrm = m.vertex_normals.copy()
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
            name="Gold", baseColorFactor=[255, 214, 140, 255], metallicFactor=1.0, roughnessFactor=0.2))
        m.vertex_normals = nrm
        m.export(f"{OUT}/letter_{i}{'_m' if mirror else ''}.glb")
    letters.append({"i": i, "ch": ch, "x": round(adv[i] / upm + cx - width / 2, 4), "w": round(x1 - x0, 4), "tris": len(lm.faces)})
print(json.dumps(letters))
json.dump({"width_em": width, "letters": letters}, open(f"{OUT}/letters.json", "w"), indent=1)

# ---------------------------------------------------------------- mirrored copies (for the fake floor reflection)
def mirrored(path_in, path_out):
    m = trimesh.load(path_in, force="mesh", process=False)
    v = m.vertices.copy(); v[:, 1] *= -1
    n = m.vertex_normals.copy(); n[:, 1] *= -1
    mm = trimesh.Trimesh(v, m.faces[:, ::-1], vertex_normals=n, process=False)
    mm.visual = m.visual
    mm.vertex_normals = n
    mm.export(path_out)
print("mirrors ok")
