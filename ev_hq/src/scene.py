"""HQ photoreal EV explainer scene (Blender 4.x, Cycles CPU). Designere by Sajid Ahmed. No brands, no logos.
usage: blender -b -P src/scene.py -- FIRST COUNT OUTDIR      (writes OUTDIR/f_#####.png for FIRST..FIRST+COUNT-1)
env: WIDTH HEIGHT (1080x1920), ASSET_DIR (textures/HDRI from assets.py), SAMPLES (96), RSCALE (100 = full res, percent),
     DENOISE (1), MBLUR (1), SAVE_BLEND (path, optional)."""
import bpy, bmesh, math, os, sys, time
from mathutils import Vector, Matrix, Quaternion
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
from common import B, sat, mix, ease, win

T0 = time.time()
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FIRST = int(argv[0]) if len(argv) > 0 else 0
COUNT = int(argv[1]) if len(argv) > 1 else 1
OUTDIR = argv[2] if len(argv) > 2 else "/tmp/evhq_frames"
W = int(os.environ.get("WIDTH", 1080)); H = int(os.environ.get("HEIGHT", 1920))
ASSETS = os.environ.get("ASSET_DIR", os.path.join(C.ROOT, ".assets"))
SAMPLES = int(os.environ.get("SAMPLES", 32))
SAMPLES_CLOSE = int(os.environ.get("SAMPLES_CLOSE", 24))
RSCALE = int(os.environ.get("RSCALE", 100))
DENOISE = os.environ.get("DENOISE", "1") == "1"
MBLUR = os.environ.get("MBLUR", "1") == "1"
FPS = C.FPS
LO, HI = max(0, FIRST - 2), FIRST + COUNT + 2       # keyframed range for this shard
FR = list(range(LO, HI + 1))

# ------------------------------------------------------------------ reset
for ob in list(bpy.data.objects): bpy.data.objects.remove(ob, do_unlink=True)
for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.curves, bpy.data.lights, bpy.data.cameras, bpy.data.images):
    for b in list(coll): coll.remove(b)
SC = bpy.context.scene
COLL = SC.collection
V = Vector

# ------------------------------------------------------------------ keyframe helpers
ANIM = []   # (id, path, index, func(f)->value, interpolation)
def key(idb, path, index, fn, interp="LINEAR"): ANIM.append((idb, path, index, fn, interp))
def bake_keys():
    for idb, path, index, fn, interp in ANIM:
        ad = idb.animation_data_create()
        if ad.action is None: ad.action = bpy.data.actions.new((getattr(idb, "name", "id") or "id") + "_act")
        fc = ad.action.fcurves.find(path, index=index) or ad.action.fcurves.new(path, index=index)
        fc.keyframe_points.add(len(FR))
        co = []
        for f in FR: co += [float(f), float(fn(f))]
        fc.keyframe_points.foreach_set("co", co)
        for kp in fc.keyframe_points: kp.interpolation = interp
        fc.update()

def T(f): return f / FPS

# ------------------------------------------------------------------ mesh builder
class MB:
    def __init__(s): s.v = []; s.f = []; s.m = []; s.uv = []
    def vert(s, p): s.v.append(tuple(p)); return len(s.v) - 1
    def face(s, idx, m=0, uv=None): s.f.append(tuple(idx)); s.m.append(m); s.uv.append(uv)
    def box(s, c, hx, hy, hz, m=0, ax=(V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1)))):
        c = V(c); X, Y, Z = ax[0] * hx, ax[1] * hy, ax[2] * hz
        P = [s.vert(c + X * i + Y * j + Z * k) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
        for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            s.face([P[i] for i in q], m)
    def ring_pts(s, c, e1, e2, r, n, a0=0.0, a1=2 * math.pi, closed=True):
        out = []
        for i in range(n if closed else n + 1):
            a = a0 + (a1 - a0) * i / n
            out.append(s.vert(c + (e1 * math.cos(a) + e2 * math.sin(a)) * r))
        return out
    def revolve(s, prof, c, axis="Y", n=64, closed_prof=True, m=0, a0=0.0, a1=2 * math.pi, full=True, sgn=1.0):
        """prof: list of (a, r): axial offset + radius. axis Y (lateral) with e1=X, e2=Z."""
        c = V(c)
        ax = V((0, sgn, 0)) if axis == "Y" else V((1, 0, 0)) if axis == "X" else V((0, 0, 1))
        e1 = V((1, 0, 0)) if axis != "X" else V((0, 1, 0))
        e2 = V((0, 0, 1)) if axis != "Z" else V((0, 1, 0))
        segs = n if full else n + 1
        grid = []
        for i in range(segs):
            th = a0 + (a1 - a0) * i / n
            d = e1 * math.cos(th) + e2 * math.sin(th)
            grid.append([s.vert(c + ax * a + d * r) for a, r in prof])
        np_ = len(prof); nj = np_ if closed_prof else np_ - 1
        ni = segs if full else segs - 1
        for i in range(ni):
            i2 = (i + 1) % segs
            for j in range(nj):
                j2 = (j + 1) % np_
                s.face((grid[i][j], grid[i2][j], grid[i2][j2], grid[i][j2]), m)
        return grid
    def cyl(s, p0, p1, r0, r1=None, n=24, m=0, caps=True):
        r1 = r0 if r1 is None else r1
        p0, p1 = V(p0), V(p1); a = (p1 - p0).normalized()
        e1 = a.orthogonal().normalized(); e2 = a.cross(e1)
        A = s.ring_pts(p0, e1, e2, r0, n); Bq = s.ring_pts(p1, e1, e2, r1, n)
        for i in range(n):
            j = (i + 1) % n; s.face((A[i], A[j], Bq[j], Bq[i]), m)
        if caps: s.face(list(reversed(A)), m); s.face(Bq, m)
    def tube(s, pts, r, n=12, m=0, caps=True, uvlen=True):
        pts = [V(p) for p in pts]
        if len(pts) < 2: return
        T_ = []
        for i in range(len(pts)):
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]); T_.append(d.normalized() if d.length > 1e-9 else V((1, 0, 0)))
        nrm = T_[0].orthogonal().normalized(); rings = []; L = 0.0; Ls = []
        for i, p in enumerate(pts):
            if i > 0:
                L += (p - pts[i - 1]).length
                nrm = (nrm - T_[i] * nrm.dot(T_[i])).normalized()
            Ls.append(L); b = T_[i].cross(nrm)
            rings.append([s.vert(p + (nrm * math.cos(2 * math.pi * k / n) + b * math.sin(2 * math.pi * k / n)) * r) for k in range(n)])
        for i in range(len(pts) - 1):
            for k in range(n):
                k2 = (k + 1) % n
                uv = [(Ls[i], k / n), (Ls[i + 1], k / n), (Ls[i + 1], (k + 1) / n), (Ls[i], (k + 1) / n)] if uvlen else None
                s.face((rings[i][k], rings[i + 1][k], rings[i + 1][k2], rings[i][k2]), m, uv)
        if caps:
            s.face(list(reversed(rings[0])), m, [(0, 0)] * n if uvlen else None)
            s.face(rings[-1], m, [(L, 0)] * n if uvlen else None)
        return L
    def obj(s, name, mats, smooth=True, sharp=None, parent=None, loc=None, recalc=True):
        me = bpy.data.meshes.new(name); me.from_pydata(s.v, [], s.f); me.validate(); me.update()
        if recalc:
            bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
        if any(u is not None for u in s.uv) and len(me.polygons) == len(s.f):
            lay = me.uv_layers.new(name="UVMap")
            for pi, poly in enumerate(me.polygons):
                u = s.uv[pi]
                if u is None: continue
                for k, li in enumerate(poly.loop_indices): lay.data[li].uv = u[k % len(u)]
        for m in mats: me.materials.append(m)
        if len(me.polygons) == len(s.m):
            me.polygons.foreach_set("material_index", s.m)
        me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
        if sharp is not None and smooth:
            try: me.set_sharp_from_angle(angle=math.radians(sharp))
            except Exception: pass
        ob = bpy.data.objects.new(name, me); COLL.objects.link(ob)
        if parent is not None: ob.parent = parent
        if loc is not None: ob.location = loc
        return ob

def bevel(ob, w=.003, seg=2, angle=40):
    md = ob.modifiers.new("bevel", "BEVEL"); md.width = w; md.segments = seg; md.limit_method = "ANGLE"
    md.angle_limit = math.radians(angle); md.harden_normals = False; md.use_clamp_overlap = True
    return md

def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None); COLL.objects.link(e); e.location = loc
    if parent: e.parent = parent
    return e

# ------------------------------------------------------------------ node helpers
IMG = {}
def img(path, cs):
    k = (path, cs)
    if k not in IMG:
        im = bpy.data.images.load(path); im.colorspace_settings.name = cs; IMG[k] = im
    return IMG[k]

class G:
    def __init__(s, name):
        s.mat = bpy.data.materials.new(name); s.mat.use_nodes = True
        s.nt = s.mat.node_tree; s.nt.nodes.clear(); s.N = s.nt.nodes; s.L = s.nt.links
        s.out = s.N.new("ShaderNodeOutputMaterial")
        s._tc = None
    def set(s, sock, v):
        if isinstance(v, bpy.types.NodeSocket): s.L.new(v, sock)
        elif v is not None: sock.default_value = v
    def node(s, typ, **inp):
        n = s.N.new(typ)
        for k, v in inp.items():
            s.set(n.inputs[k], v)
        return n
    def tc(s):
        if s._tc is None: s._tc = s.N.new("ShaderNodeTexCoord")
        return s._tc
    def math(s, op, a, b=0.0, clamp=False):
        n = s.N.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        s.set(n.inputs[0], a); s.set(n.inputs[1], b); return n.outputs[0]
    def ss(s, x, lo, hi):
        n = s.N.new("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"; n.clamp = True
        s.set(n.inputs["Value"], x); n.inputs["From Min"].default_value = lo; n.inputs["From Max"].default_value = hi
        return n.outputs["Result"]
    def remap(s, x, a, b, c, d):
        n = s.N.new("ShaderNodeMapRange"); n.clamp = False
        s.set(n.inputs["Value"], x); n.inputs["From Min"].default_value = a; n.inputs["From Max"].default_value = b
        n.inputs["To Min"].default_value = c; n.inputs["To Max"].default_value = d
        return n.outputs["Result"]
    def value(s, v=0.0, label=None):
        n = s.N.new("ShaderNodeValue"); n.outputs[0].default_value = v
        if label: n.name = label; n.label = label
        return n
    def keyval(s, label, fn, interp="LINEAR"):
        n = s.value(float(fn(FR[0])), label)
        key(s.nt, f'nodes["{n.name}"].outputs[0].default_value', 0, fn, interp)
        return n.outputs[0]
    def mixc(s, a, b, fac, blend="MIX"):
        n = s.N.new("ShaderNodeMix"); n.data_type = "RGBA"; n.blend_type = blend
        s.set(n.inputs[0], fac); s.set(n.inputs[6], a); s.set(n.inputs[7], b); return n.outputs[2]
    def mixs(s, a, b, fac):
        n = s.N.new("ShaderNodeMixShader"); s.set(n.inputs[0], fac); s.L.new(a, n.inputs[1]); s.L.new(b, n.inputs[2]); return n.outputs[0]
    def addsh(s, a, b):
        n = s.N.new("ShaderNodeAddShader"); s.L.new(a, n.inputs[0]); s.L.new(b, n.inputs[1]); return n.outputs[0]
    def sep(s, vec):
        n = s.N.new("ShaderNodeSeparateXYZ"); s.set(n.inputs[0], vec); return n.outputs
    def tex(s, key_, scale=1.0, coord="Object", proj="BOX", blend=.3, rot=(0, 0, 0), loc=(0, 0, 0), only=None):
        mp = s.N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (scale, scale, scale)
        mp.inputs["Rotation"].default_value = rot; mp.inputs["Location"].default_value = loc
        s.L.new(s.tc().outputs[coord], mp.inputs["Vector"])
        res = {"mapping": mp}
        for nm, cs in (("color", "sRGB"), ("rough", "Non-Color"), ("normal", "Non-Color"), ("metal", "Non-Color")):
            p = os.path.join(ASSETS, key_, nm + ".jpg")
            if not os.path.exists(p) or (only is not None and nm not in only): continue
            t = s.N.new("ShaderNodeTexImage"); t.image = img(p, cs)
            t.projection = proj if coord != "UV" else "FLAT"; t.projection_blend = blend
            s.L.new(mp.outputs["Vector"], t.inputs["Vector"]); res[nm] = t.outputs["Color"]
        return res
    def nmap(s, col, strength=1.0):
        n = s.N.new("ShaderNodeNormalMap"); n.inputs["Strength"].default_value = strength; s.L.new(col, n.inputs["Color"]); return n.outputs[0]
    def bump(s, height, strength=.2, dist=.001, normal=None):
        n = s.N.new("ShaderNodeBump"); n.inputs["Strength"].default_value = strength; n.inputs["Distance"].default_value = dist
        s.set(n.inputs["Height"], height)
        if normal is not None: s.L.new(normal, n.inputs["Normal"])
        return n.outputs[0]
    def bsdf(s, **kw):
        n = s.N.new("ShaderNodeBsdfPrincipled")
        for k, v in kw.items(): s.set(n.inputs[k], v)
        return n
    def finish(s, sh, disp=None):
        s.L.new(sh, s.out.inputs["Surface"]); return s.mat

def pbr(name, key_, scale=1.0, tint=(1, 1, 1, 1), rough=(0.0, 1.0), metal=None, nstr=1.0, aniso=0.0, coat=0.0,
        coat_r=.05, coord="Object", proj="BOX", spec=.5, emis=None, extra_bump=None, ghost=False, ret_g=False):
    g = G(name)
    pure_metal = metal is not None and metal >= 1.0
    t = g.tex(key_, scale, coord, proj, only=("rough", "normal") if pure_metal else ("color", "rough", "normal") if metal is not None else None)
    if pure_metal: col = tint
    else: col = g.mixc(t["color"], tint, 1.0, "MULTIPLY") if tint != (1, 1, 1, 1) else t["color"]
    r = g.remap(t["rough"], 0, 1, rough[0], rough[1]) if "rough" in t else rough[0]
    n = g.nmap(t["normal"], nstr) if "normal" in t else None
    if extra_bump is not None: n = extra_bump(g, n)
    m = metal if metal is not None else (t["metal"] if "metal" in t else 0.0)
    b = g.bsdf(**{"Base Color": col, "Roughness": r, "Metallic": m, "Specular IOR Level": spec, "Anisotropic": aniso,
                  "Coat Weight": coat, "Coat Roughness": coat_r})
    if n is not None: g.L.new(n, b.inputs["Normal"])
    if emis is not None:
        g.set(b.inputs["Emission Color"], emis[0]); g.set(b.inputs["Emission Strength"], emis[1])
    sh = b.outputs[0]
    if ghost: sh = ghost_wrap(g, sh)
    g.finish(sh)
    return (g.mat, g) if ret_g else g.mat

def ghost_wrap(g, sh, k=1.0):
    """x-ray: fades a body-shell shader into a clear, faintly rim-lit glass shell (keyed by common.xray_at)."""
    xr = g.keyval("xray", lambda f: C.xray_at(T(f)))
    lw = g.node("ShaderNodeLayerWeight", Blend=.35)
    tr = g.node("ShaderNodeBsdfTransparent").outputs[0]
    gl = g.node("ShaderNodeBsdfGlossy", Color=(1, 1, 1, 1), Roughness=.10).outputs[0]
    front = g.math("SUBTRACT", 1.0, g.node("ShaderNodeNewGeometry").outputs["Backfacing"])   # far side of the shell stays clear
    fres = g.math("MULTIPLY", g.math("MULTIPLY", lw.outputs["Fresnel"], .20 * k), front)
    shell = g.mixs(tr, gl, fres)
    em = g.node("ShaderNodeEmission", Color=(.42, .66, 1.0, 1))
    g.set(em.inputs["Strength"], g.math("MULTIPLY", g.math("MULTIPLY", g.math("POWER", lw.outputs["Facing"], 4.0), .22 * k), front))
    shell = g.addsh(shell, em.outputs[0])
    return g.mixs(sh, shell, xr)

# ------------------------------------------------------------------ materials
def M_paint():
    g = G("CarPaint")
    ob = g.tc().outputs["Object"]; X, Y, Z = g.sep(ob)
    absY = g.math("ABSOLUTE", Y)
    xin = g.math("MULTIPLY", g.ss(X, -1.64, -1.58), g.math("SUBTRACT", 1.0, g.ss(X, 1.06, 1.10)))
    glass = g.math("MULTIPLY", g.ss(Z, 1.032, 1.038), xin)
    trim = g.math("MULTIPLY", g.math("MULTIPLY", g.ss(Z, 1.016, 1.020), g.math("SUBTRACT", 1.0, g.ss(Z, 1.030, 1.034))), xin)
    sill = g.math("SUBTRACT", 1.0, g.ss(Z, .352, .362))
    side = g.ss(absY, .55, .62)
    seam = 0.0
    for xs, z0, z1 in ((.98, .37, 1.02), (-.27, .37, 1.02), (-1.30, .62, 1.02)):
        d = g.math("ABSOLUTE", g.math("SUBTRACT", X, xs))
        l = g.math("SUBTRACT", 1.0, g.ss(d, .0010, .0020))
        l = g.math("MULTIPLY", l, g.math("MULTIPLY", g.ss(Z, z0, z0 + .01), g.math("SUBTRACT", 1.0, g.ss(Z, z1, z1 + .01))))
        seam = l if seam == 0.0 else g.math("MAXIMUM", seam, l)
    for xh in (.62, -.62):  # flush door handles
        h = g.math("MULTIPLY", g.math("SUBTRACT", 1.0, g.ss(g.math("ABSOLUTE", g.math("SUBTRACT", X, xh)), .075, .08)),
                   g.math("SUBTRACT", 1.0, g.ss(g.math("ABSOLUTE", g.math("SUBTRACT", Z, .935)), .012, .016)))
        seam = g.math("MAXIMUM", seam, g.math("MULTIPLY", h, .55))
    seam = g.math("MULTIPLY", seam, side)
    # paint: deep metallic graphite-blue with flakes + clearcoat
    vor = g.node("ShaderNodeTexVoronoi", Vector=ob, Scale=2600.0)
    flake_h = vor.outputs["Distance"]
    nb = g.bump(flake_h, .22, .00015)
    fcol = g.mixc((.0045, .009, .020, 1), (.020, .034, .062, 1), g.math("POWER", vor.outputs["Color"], 1.0), "MIX")
    noise = g.node("ShaderNodeTexNoise", Vector=ob, Scale=3.0, Detail=4.0)
    cr = g.remap(noise.outputs["Fac"], .3, .7, .012, .035)
    peel = g.node("ShaderNodeTexNoise", Vector=ob, Scale=420.0, Detail=2.0)
    cn = g.bump(peel.outputs["Fac"], .035, .0005)
    paint = g.bsdf(**{"Base Color": fcol, "Metallic": .88, "Roughness": .24, "Coat Weight": 1.0, "Coat Roughness": cr,
                      "Coat IOR": 1.5, "Specular IOR Level": .5}); g.L.new(nb, paint.inputs["Normal"]); g.L.new(cn, paint.inputs["Coat Normal"])
    t = g.tex("plastic_dark", 2.0)
    plast = g.bsdf(**{"Base Color": g.mixc(t["color"], (.30, .30, .32, 1), 1.0, "MULTIPLY"), "Roughness": g.remap(t["rough"], 0, 1, .38, .62)})
    g.L.new(g.nmap(t["normal"], .6), plast.inputs["Normal"])
    glassb = g.bsdf(**{"Base Color": (.006, .007, .008, 1), "Roughness": .02, "Specular IOR Level": .5, "Coat Weight": .0})
    pblack = g.bsdf(**{"Base Color": (.004, .004, .005, 1), "Roughness": .06, "Coat Weight": .6, "Coat Roughness": .02})
    gapd = g.bsdf(**{"Base Color": (.002, .002, .002, 1), "Roughness": .6})
    sh = g.mixs(paint.outputs[0], gapd.outputs[0], seam)
    sh = g.mixs(sh, plast.outputs[0], sill)
    sh = g.mixs(sh, glassb.outputs[0], glass)
    sh = g.mixs(sh, pblack.outputs[0], trim)
    return g.finish(ghost_wrap(g, sh))

def M_flat(name, col, rough=.5, metal=0.0, ghost=False, emis=None, coat=0.0):
    g = G(name); b = g.bsdf(**{"Base Color": col, "Roughness": rough, "Metallic": metal, "Coat Weight": coat})
    if emis: g.set(b.inputs["Emission Color"], emis[0]); g.set(b.inputs["Emission Strength"], emis[1])
    sh = b.outputs[0]
    if ghost: sh = ghost_wrap(g, sh)
    return g.finish(sh)

def M_light(name, col, strength):
    g = G(name)
    b = g.bsdf(**{"Base Color": (.9, .9, .9, 1), "Roughness": .05, "Emission Color": col, "Emission Strength": strength, "Coat Weight": 1.0})
    return g.finish(b.outputs[0])

def M_emit_key(name, col, fn, base=(.02, .02, .02, 1), rough=.3):
    g = G(name); s = g.keyval("amt", fn)
    b = g.bsdf(**{"Base Color": base, "Roughness": rough, "Emission Color": col, "Emission Strength": s})
    return g.finish(b.outputs[0])

def M_flow(name, col_a, col_b, amt_fn, phase_fn, mix_fn, dens=7.0, strength=7.0, sharp=8.0):
    """transparent sleeve with travelling emissive pulses (UV.x = arc length in metres)."""
    g = G(name)
    u = g.sep(g.tc().outputs["UV"])[0]
    ph = g.keyval("phase", phase_fn); amt = g.keyval("amt", amt_fn); mx = g.keyval("mix", mix_fn)
    x = g.math("SUBTRACT", g.math("MULTIPLY", u, dens), ph)
    wave = g.math("POWER", g.math("ADD", g.math("MULTIPLY", g.math("SINE", g.math("MULTIPLY", x, 2 * math.pi)), .5), .5), sharp)
    fac = g.math("MULTIPLY", wave, amt, clamp=True)
    col = g.mixc(col_a, col_b, mx)
    em = g.node("ShaderNodeEmission", Color=col, Strength=strength).outputs[0]
    tr = g.node("ShaderNodeBsdfTransparent").outputs[0]
    return g.finish(g.mixs(tr, em, fac))

def M_lam():   # laminated electrical steel
    def lam(g, n):
        X, Y, Z = g.sep(g.tc().outputs["Object"])
        w = g.node("ShaderNodeTexWave", Vector=g.tc().outputs["Object"], Scale=1.0)
        w.wave_type = "BANDS"; w.bands_direction = "Y"
        w.inputs["Scale"].default_value = 520.0
        w.inputs["Distortion"].default_value = .3
        return g.bump(w.outputs["Fac"], .25, .0004, n)
    return pbr("LaminatedSteel", "steel_blue", 6.0, (.62, .64, .68, 1), (.25, .42), metal=1.0, nstr=.4, extra_bump=lam)

def build_materials():
    M = {}
    M["paint"] = M_paint()
    M["liner"] = pbr("ArchLiner", "plastic_dark", 2.0, (.20, .20, .21, 1), (.55, .8), metal=0.0, nstr=.8, ghost=True)
    M["mirror"] = M["paint"]
    M["head"] = M_light("HeadLED", (1.0, .97, .92, 1), 5.0)
    M["tail"] = M_light("TailLED", (1.0, .05, .03, 1), 7.0)
    M["lens"] = M_flat("ProjectorLens", (.02, .02, .025, 1), .05, 0.0, coat=1.0)
    M["chrome"] = M_flat("Chrome", (.9, .9, .92, 1), .06, 1.0)
    def tread(g, n):
        ob = g.tc().outputs["Object"]; X, Y, Z = g.sep(ob)
        ang = g.math("ARCTAN2", Z, X)
        r = g.math("SQRT", g.math("ADD", g.math("MULTIPLY", X, X), g.math("MULTIPLY", Z, Z)))
        msk = g.ss(r, .334, .337)
        v = g.math("FRACT", g.math("ADD", g.math("MULTIPLY", ang, 72 / (2 * math.pi)), g.math("MULTIPLY", g.math("ABSOLUTE", Y), 6.0)))
        sipe = g.math("MULTIPLY", g.ss(g.math("ABSOLUTE", g.math("SUBTRACT", v, .5)), .40, .47), msk)
        return g.bump(sipe, .6, .002, n)
    M["tyre"] = pbr("TyreRubber", "rubber", 8.0, (.055, .055, .058, 1), (.68, .95), metal=0.0, nstr=.7, spec=.25, extra_bump=tread)
    M["rim"] = pbr("AlloyRim", "steel", 3.0, (.34, .35, .37, 1), (.16, .30), metal=1.0, nstr=.25, coat=.6, coat_r=.08)
    M["rimlip"] = pbr("MachinedLip", "alu_brushed", 6.0, (.95, .95, .96, 1), (.10, .22), metal=1.0, nstr=.3, aniso=.6)
    M["disc"] = pbr("BrakeDisc", "steel_blue", 4.0, (.70, .70, .72, 1), (.22, .40), metal=1.0, nstr=.5, aniso=.5)
    M["caliper"] = M_flat("Caliper", (.11, .115, .125, 1), .35, .6, coat=.8)
    M["alu"] = pbr("BrushedAlu", "alu_brushed", 2.5, (.85, .86, .88, 1), (.18, .34), metal=1.0, nstr=.5)
    M["cast"] = pbr("CastAlu", "alu_brushed", 1.2, (.62, .63, .65, 1), (.38, .55), metal=1.0, nstr=1.0)
    M["steel"] = pbr("MachinedSteel", "steel", 3.0, (.80, .81, .83, 1), (.12, .28), metal=1.0, nstr=.4)
    M["shaft"] = pbr("PolishedShaft", "steel", 6.0, (.92, .92, .93, 1), (.06, .14), metal=1.0, nstr=.2, aniso=.7)
    M["copper"] = pbr("CopperWinding", "copper", 5.0, (1, .86, .78, 1), (.18, .34), metal=1.0, nstr=.6, coat=.7, coat_r=.12)
    M["bus"] = pbr("CopperBusbar", "copper_bus", 4.0, (1, 1, 1, 1), (.15, .30), metal=1.0, nstr=.5)
    M["lam"] = M_lam()
    M["magnet"] = pbr("Magnet", "steel", 8.0, (.55, .56, .6, 1), (.18, .3), metal=1.0, nstr=.3)
    M["cell"] = pbr("CellSleeve", "plastic_dark", 10.0, (.10, .26, .55, 1), (.22, .35), metal=0.0, nstr=.5, coat=.5, coat_r=.1)
    M["celltop"] = M_emit_key("CellTop", (.30, 1.0, .85, 1), lambda f: .9 * win(T(f), 8.0, 12.4, .5) + 1.2 * win(T(f), 46.4, 55.6, .5) * (.5 + .5 * math.sin(T(f) * 5)),
                              base=(.78, .78, .80, 1), rough=.25)
    M["celltop"].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    M["module"] = pbr("ModuleHousing", "plastic_dark", 3.0, (.42, .44, .48, 1), (.35, .55), metal=0.0, nstr=.6)
    M["hv"] = pbr("HVCableOrange", "rubber", 30.0, (1.0, .30, .035, 1), (.38, .55), metal=0.0, nstr=.4, coord="UV", spec=.45)
    M["blackrub"] = pbr("BlackRubber", "rubber", 30.0, (.25, .25, .26, 1), (.45, .7), metal=0.0, nstr=.5, coord="UV")
    M["boot"] = pbr("CVBoot", "rubber", 10.0, (.22, .22, .23, 1), (.35, .5), metal=0.0, nstr=.4)
    M["blackplast"] = pbr("BlackPlastic", "plastic_dark", 4.0, (.35, .35, .37, 1), (.30, .5), metal=0.0, nstr=.6)
    M["whiteplast"] = pbr("WhitePlastic", "plastic_white", 2.0, (.92, .93, .94, 1), (.18, .32), metal=0.0, nstr=.4, coat=.4)
    M["carbon"] = pbr("CarbonFibre", "carbon", 6.0, (.55, .55, .6, 1), (.20, .35), metal=None, nstr=.8, coat=1.0, coat_r=.03)
    M["cabinet"] = M_flat("CabinetPaint", (.045, .048, .055, 1), .38, .3, coat=.5)
    M["pcb"] = M_flat("PCB", (.02, .16, .07, 1), .35, 0.0, coat=.6)
    M["igbt"] = M_emit_key("IGBT", (1.0, .55, .12, 1), lambda f: 1.6 * win(T(f), 17.0, 24.9, .5) * (.55 + .45 * math.sin(C.field_angle(f) * 3)),
                           base=(.025, .025, .028, 1), rough=.4)
    M["cap"] = M_flat("FilmCap", (.75, .6, .12, 1), .4, 0.0, coat=.3)
    M["led_ac"] = M_emit_key("LED_AC", (.25, .85, 1.0, 1), lambda f: 4.0 * (.25 + .75 * C.acplug_at(T(f)) * (.6 + .4 * math.sin(T(f) * 4))))
    M["led_dc"] = M_emit_key("LED_DC", (1.0, .72, .25, 1), lambda f: 5.0 * (.3 + .7 * C.dcplug_at(T(f))))
    M["led_port"] = M_emit_key("LED_Port", (.25, 1.0, .45, 1), lambda f: 3.0 * max(C.acplug_at(T(f)), C.dcplug_at(T(f))) * (.6 + .4 * math.sin(T(f) * 5)))
    # DC charger screen (generic UI image generated by build.sh)
    g = G("Screen"); scr = os.path.join(ASSETS, "screen.png")
    if os.path.exists(scr):
        t = g.N.new("ShaderNodeTexImage"); t.image = img(scr, "sRGB"); g.L.new(g.tc().outputs["UV"], t.inputs["Vector"])
        b = g.bsdf(**{"Base Color": (0, 0, 0, 1), "Roughness": .05, "Emission Color": t.outputs["Color"], "Emission Strength": 2.2, "Coat Weight": 1.0})
    else:
        b = g.bsdf(**{"Base Color": (0, 0, 0, 1), "Emission Color": (.1, .3, .6, 1), "Emission Strength": 1.5})
    M["screen"] = g.finish(b.outputs[0])
    M["darkglass"] = M_flat("DarkGlass", (.01, .012, .014, 1), .03, 0.0, coat=1.0)
    # floor: polished garage concrete, scrolls with the drive (car drives forward)
    g = G("Floor"); t = g.tex("floor", .30)
    key(g.nt, f'nodes["{t["mapping"].name}"].inputs[1].default_value', 0, lambda f: C.ang_at(f) * C.WR * .30)  # texture space = 0.30 * world
    X, Y, Z = g.sep(g.tc().outputs["Object"])
    dist = g.math("SQRT", g.math("ADD", g.math("MULTIPLY", X, X), g.math("MULTIPLY", Y, Y)))
    fadek = g.ss(dist, 3.2, 9.5)
    col = g.mixc(g.mixc(t["color"], (.055, .056, .06, 1), 1.0, "MULTIPLY"), (.002, .002, .0025, 1), fadek)
    rough = g.remap(t["rough"], 0, 1, .04, .30)
    b = g.bsdf(**{"Base Color": col, "Roughness": rough, "Specular IOR Level": .5})
    g.L.new(g.nmap(t["normal"], .45), b.inputs["Normal"])
    M["floor"] = g.finish(b.outputs[0])
    # rotating-field visual (local +X lobe; object rotates with the field)
    g = G("Field")
    X, Y, Z = g.sep(g.tc().outputs["Object"])
    a = g.math("ARCTAN2", Z, X)
    lobe = g.math("POWER", g.math("ABSOLUTE", g.math("COSINE", a)), 6.0)
    r = g.math("SQRT", g.math("ADD", g.math("MULTIPLY", X, X), g.math("MULTIPLY", Z, Z)))
    rad = g.math("MULTIPLY", g.ss(r, .085, .10), g.math("SUBTRACT", 1.0, g.ss(r, .15, .168)))
    vis = g.keyval("amt", lambda f: C.fieldvis_at(T(f)))
    fac = g.math("MULTIPLY", g.math("MULTIPLY", lobe, rad), vis, clamp=True)
    em = g.node("ShaderNodeEmission", Color=(.30, .58, 1.0, 1), Strength=9.0).outputs[0]
    M["field"] = g.finish(g.mixs(g.node("ShaderNodeBsdfTransparent").outputs[0], em, g.math("MULTIPLY", fac, .9)))
    return M

# ------------------------------------------------------------------ body
def chaikin(P, it=3):
    for _ in range(it):
        N = [P[0]]
        for a, b in zip(P[:-1], P[1:]):
            N.append((.75 * a[0] + .25 * b[0], .75 * a[1] + .25 * b[1])); N.append((.25 * a[0] + .75 * b[0], .25 * a[1] + .75 * b[1]))
        N.append(P[-1]); P = N
    return P
TOP = chaikin([(2.36, .60), (2.30, .78), (2.12, .87), (1.6, .94), (1.08, 1.02), (.80, 1.16), (.35, 1.41), (-.10, 1.465),
               (-.85, 1.405), (-1.42, 1.18), (-1.80, 1.07), (-2.20, 1.02), (-2.36, .86)])
BOT = chaikin([(2.36, .34), (2.15, .21), (1.85, .165), (-1.90, .165), (-2.20, .21), (-2.36, .38)], 2)
def interp(P, x):
    P = sorted(P)
    if x <= P[0][0]: return P[0][1]
    for a, b in zip(P[:-1], P[1:]):
        if a[0] <= x <= b[0]: return mix(a[1], b[1], (x - a[0]) / max(b[0] - a[0], 1e-9))
    return P[-1][1]
BELT = 1.02
def section(x, n=88):
    yt, yb = interp(TOP, x), interp(BOT, x)
    u = x / 2.36
    plan = max(0.0, 1 - abs(u) ** 5) ** (1 / 5)
    wmax = .935 - .025 * sat((x - 1.4) / .9) - .015 * sat((-x - 1.6) / .7)
    Wd = wmax * max(plan, .02)
    ys = .90 if yt > 1.0 else yb + .62 * (yt - yb)
    ys = min(ys, yt - .03)
    nu = mix(4.2, 2.5, sat((yt - 1.0) / .40)); nl = 9.0
    pts = []
    for i in range(n):
        ph = 2 * math.pi * i / n - math.pi / 2           # start at bottom centre, go +lateral first
        c, s = math.cos(ph), math.sin(ph)
        nn = nu if s > 0 else nl
        lat = Wd * math.copysign(abs(c) ** (2 / nn), c)
        up = ys + ((yt - ys) if s > 0 else (ys - yb)) * math.copysign(abs(s) ** (2 / nn), s)
        if up > BELT and yt > BELT + .01:
            k = (up - BELT) / max(yt - BELT, 1e-3); lat *= mix(1.0, .70, k ** 1.2)
        pts.append((lat, up))
    return pts

def build_body(M):
    mb = MB(); NS = 120; rings = []
    for i in range(NS):
        v = -1 + 2 * i / (NS - 1); x = 2.355 * math.sin(.5 * math.pi * v * .997)
        rings.append([mb.vert((x, -lat, up)) for lat, up in section(x)])
    n = len(rings[0])
    for i in range(NS - 1):
        for j in range(n):
            j2 = (j + 1) % n; mb.face((rings[i][j], rings[i + 1][j], rings[i + 1][j2], rings[i][j2]))
    mb.face(rings[0]); mb.face(list(reversed(rings[-1])))
    body = mb.obj("Body", [M["paint"]], smooth=True)
    # normals outward
    bm = bmesh.new(); bm.from_mesh(body.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(body.data); bm.free()
    sub = body.modifiers.new("sub", "SUBSURF"); sub.levels = 1; sub.render_levels = 1
    for ax in (C.AXF, C.AXR):
        cm = MB(); cm.cyl((ax, -1.6, C.WR), (ax, 1.6, C.WR), .405, n=96)
        cut = cm.obj("archcut", []); cut.hide_render = True; cut.hide_viewport = True
        bo = body.modifiers.new("arch", "BOOLEAN"); bo.object = cut; bo.solver = "EXACT"; bo.operation = "DIFFERENCE"
    bpy.context.view_layer.objects.active = body
    for md in list(body.modifiers):
        with bpy.context.temp_override(object=body, active_object=body):
            bpy.ops.object.modifier_apply(modifier=md.name)
    for o in [o for o in bpy.data.objects if o.name.startswith("archcut")]: bpy.data.objects.remove(o, do_unlink=True)
    body.data.polygons.foreach_set("use_smooth", [True] * len(body.data.polygons))
    try: body.data.set_sharp_from_angle(angle=math.radians(50))
    except Exception: pass
    return body

def xray_visibility(obs):
    for o in obs:
        for attr in ("visible_shadow", "visible_diffuse", "visible_glossy"):
            key(o, attr, 0, lambda f: 1.0 if C.xray_at(T(f)) < .5 else 0.0, "CONSTANT")

def raycast(ob, o, d):
    mw = ob.matrix_world; inv = mw.inverted()
    ok, loc, nrm, _ = ob.ray_cast(inv @ V(o), (inv.to_3x3() @ V(d)).normalized())
    return (mw @ loc, (mw.to_3x3() @ nrm).normalized()) if ok else (None, None)

def body_details(M, body):
    # wheel-arch liners + lips
    mb = MB(); lip = MB()
    for ax in (C.AXF, C.AXR):
        for sd in (-1, 1):
            prof = [(sd * .58, .41), (sd * .97, .41)]
            mb.revolve(prof, (ax, 0, C.WR), "Y", 48, closed_prof=False, a0=-.15, a1=math.pi + .15, full=False)
            pts = []
            for k in range(41):
                a = -.12 + (math.pi + .24) * k / 40
                p = V((ax + .412 * math.cos(a), 0, C.WR + .412 * math.sin(a)))
                hit, nn = raycast(body, (p.x, sd * 3.0, p.z), (0, -sd, 0))
                if hit is not None: pts.append(hit + nn * .004)
            if len(pts) > 4: lip.tube(pts, .014, 10)
    mb.obj("ArchLiner", [M["liner"]], smooth=False)
    lip.obj("ArchLip", [M["liner"]], sharp=60)
    # light bars (ray-cast onto the body so they sit on the surface)
    for name, xdir, zc, half, mat, r in (("HeadBar", 1, .80, .74, M["head"], .010), ("TailBar", -1, .965, .86, M["tail"], .011)):
        pts = []
        for k in range(61):
            y = -half + 2 * half * k / 60
            z = zc - (.035 * (abs(y) / half) ** 2 if xdir > 0 else 0)
            hit, nn = raycast(body, (xdir * 6, y, z), (-xdir, 0, 0))
            if hit is not None: pts.append(hit + nn * .003)
        tb = MB(); tb.tube(pts, r, 10); tb.obj(name, [mat], sharp=80)
    # projector modules + mirrors
    pm = MB()
    for sd in (-1, 1):
        for yy in (.50, .62):
            hit, nn = raycast(body, (6, sd * yy, .72), (-1, 0, 0))
            if hit is not None: pm.cyl(hit - nn * .01, hit + nn * .006, .028, n=24)
    pm.obj("Projectors", [M["lens"]], sharp=40)
    mr = MB()
    for sd in (-1, 1):
        hit, nn = raycast(body, (.92, sd * 3, 1.05), (0, -sd, 0))
        if hit is None: continue
        c = hit + V((0, sd * .10, .03))
        mr.cyl(hit - V((0, sd * .01, 0)), c, .018, .014, n=12)
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=1.0)
        for v_ in bm.verts: v_.co = V((v_.co.x * .085, v_.co.y * .055, v_.co.z * .045)) + c + V((-.02, sd * .03, 0))
        base = len(mr.v)
        for v_ in bm.verts: mr.vert(v_.co)
        for f_ in bm.faces: mr.face([base + v_.index for v_ in f_.verts])
        bm.free()
    mr.obj("Mirrors", [M["paint"]], sharp=70)

# ------------------------------------------------------------------ wheels
def build_wheels(M):
    roots = []
    for ax in (C.AXF, C.AXR):
        for sd in (-1, 1):      # sd = Blender lateral sign (outer face direction)
            c = V((ax, sd * C.TRK, C.WR))
            spin = empty(f"spin_{ax:+.1f}_{sd:+d}", c)
            key(spin, "rotation_euler", 1, lambda f: C.ang_at(f))
            # tyre profile (axial a, radius r); outer face = +a; mirrored by sd
            half = [(.088, .229), (.100, .252), (.107, .285), (.104, .312), (.096, .330), (.084, .339), (.070, .341)]
            tread = [(.060, .341), (.057, .333), (.049, .333), (.046, .341), (.022, .341), (.019, .334), (.011, .334), (.008, .341)]
            prof = half + tread + [(-a, r) for a, r in reversed(tread)] + [(-a, r) for a, r in reversed(half)] + [(-.088, .226), (.088, .226)]
            prof = [(sd * a, r) for a, r in prof]
            if sd < 0: prof = list(reversed(prof))
            t = MB(); t.revolve(prof, (0, 0, 0), "Y", 180, True)
            ty = t.obj("Tyre", [M["tyre"]], sharp=55, parent=spin)
            # rim barrel + lip
            rp = [(-.092, .214), (-.092, .226), (-.06, .222), (.06, .222), (.084, .229), (.096, .236), (.100, .229), (.090, .214), (.06, .208), (-.06, .208)]
            rp = [(sd * a, r) for a, r in rp]
            if sd < 0: rp = list(reversed(rp))
            rb = MB(); rb.revolve(rp, (0, 0, 0), "Y", 120, True, m=0)
            # spokes: 5 double spokes, dished
            for k in range(10):
                a0 = 2 * math.pi * (k // 2) / 5 + (.11 if k % 2 else -.11)
                segs = 6
                prev = None
                for i in range(segs + 1):
                    u = i / segs; rr = mix(.070, .212, u); ang = a0 * (1 - .15 * u) + (2 * math.pi * (k // 2) / 5) * .15 * u
                    wdt = mix(.020, .016, u); dep = mix(.034, .020, u)
                    face = mix(.062, .090, u ** .8)
                    d = V((math.cos(ang), 0, math.sin(ang))); tg = V((-math.sin(ang), 0, math.cos(ang)))
                    cen = d * rr + V((0, sd * (face - dep * .5), 0))
                    ring = [rb.vert(cen + tg * (wdt * i_) + V((0, sd * dep * .5 * j_, 0))) for i_, j_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                    if prev:
                        for q in range(4):
                            q2 = (q + 1) % 4; rb.face((prev[q], prev[q2], ring[q2], ring[q]), 0)
                    else: rb.face(list(reversed(ring)), 0)
                    prev = ring
                rb.face(prev, 0)
            rb.cyl((0, sd * .040, 0), (0, sd * .072, 0), .082, n=48, m=0)
            for k in range(5):
                a = 2 * math.pi * k / 5 + math.pi / 5
                p = V((.050 * math.cos(a), 0, .050 * math.sin(a)))
                rb.cyl(p + V((0, sd * .070, 0)), p + V((0, sd * .086, 0)), .0105, n=6, m=1)
            rb.cyl((0, sd * .070, 0), (0, sd * .080, 0), .028, n=32, m=1)
            rim = rb.obj("Rim", [M["rim"], M["chrome"]], sharp=35, parent=spin); bevel(rim, .0025, 2, 35)
            lp = MB(); lp.revolve([(sd * .084, .2295), (sd * .097, .2365), (sd * .0985, .2335), (sd * .088, .2275)], (0, 0, 0), "Y", 120, True)
            lp.obj("RimLip", [M["rimlip"]], sharp=60, parent=spin)
            dm = MB()
            dm.revolve([(sd * -.014, .090), (sd * -.014, .168), (sd * .014, .168), (sd * .014, .090)], (0, 0, 0), "Y", 72, True)
            dm.cyl((0, sd * .014, 0), (0, sd * .040, 0), .086, n=40)
            dobj = dm.obj("Disc", [M["disc"]], sharp=50, parent=spin)
            # caliper (static, upper rear of the disc)
            cm = MB()
            cm.revolve([(sd * -.032, .128), (sd * -.032, .192), (sd * .036, .192), (sd * .036, .128)], c, "Y", 18, True,
                       a0=math.radians(100 if ax > 0 else 30), a1=math.radians(150 if ax > 0 else 80), full=False)
            cal = cm.obj("Caliper", [M["caliper"]], sharp=40); bevel(cal, .004, 2, 40)
            roots.append(spin)
    return roots

# ------------------------------------------------------------------ drivetrain + pack
def gear_mesh(mb, c, r, teeth, width, m=0):
    """spur gear in the X-Z plane (axis Y), tooth 0 at angle 0."""
    mod = 2 * r / teeth; ra, rd = r + mod, r - 1.25 * mod
    pts = []
    for k in range(teeth):
        a = 2 * math.pi * k / teeth; p = 2 * math.pi / teeth
        for frac, rr in ((-.50, rd), (-.30, rd), (-.20, r), (-.11, ra), (.11, ra), (.20, r), (.30, rd)):
            # involute-ish flank: tip narrower than base
            pts.append((a + frac * p, rr))
    y0, y1 = c[1] - width / 2, c[1] + width / 2
    A = [mb.vert((c[0] + rr * math.cos(a), y0, c[2] + rr * math.sin(a))) for a, rr in pts]
    Bv = [mb.vert((c[0] + rr * math.cos(a), y1, c[2] + rr * math.sin(a))) for a, rr in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n; mb.face((A[i], A[j], Bv[j], Bv[i]), m)
    # web faces as fan to a hub ring
    hub = r * .32
    HA = [mb.vert((c[0] + hub * math.cos(a), y0, c[2] + hub * math.sin(a))) for a, _ in pts]
    HB = [mb.vert((c[0] + hub * math.cos(a), y1, c[2] + hub * math.sin(a))) for a, _ in pts]
    for i in range(n):
        j = (i + 1) % n; mb.face((A[j], A[i], HA[i], HA[j]), m); mb.face((Bv[i], Bv[j], HB[j], HB[i]), m)
        mb.face((HA[i], HB[i], HB[j], HA[j]), m)

def gear_phase(theta_a, na, nb, phi):
    """angle of gear B meshing with A (A at theta_a, centre line direction phi from A to B)"""
    c = phi + math.pi + math.pi / nb + phi * na / nb
    return -theta_a * na / nb + c

def build_drivetrain(M):
    MX, MY = C.MX, C.MY
    # ---------------- motor (axis = Blender Y; open end towards -Y, the camera side)
    def P(r, th, a): return (MX + r * math.cos(th), -a, MY + r * math.sin(th))
    hs = MB()
    hs.revolve([(0, .186), (-.345, .186), (-.345, .176), (-.012, .176), (-.012, .03), (0, .03)], (MX, 0, MY), "Y", 96, True)
    for k in range(7): hs.revolve([(-.035 - .045 * k, .186), (-.035 - .045 * k, .196), (-.050 - .045 * k, .196), (-.050 - .045 * k, .186)], (MX, 0, MY), "Y", 96, True)
    h = hs.obj("MotorHousing", [M["cast"]], sharp=40); bevel(h, .002, 2, 40)
    st = MB()
    st.revolve([(-.03, .136), (-.33, .136), (-.33, .166), (-.03, .166)], (MX, 0, MY), "Y", 144, True)
    NSL = 36
    for k in range(NSL):
        th = 2 * math.pi * (k + .5) / NSL
        d = V((math.cos(th), 0, math.sin(th))); tg = V((-math.sin(th), 0, math.cos(th)))
        c = V((MX, -.18, MY)) + d * .113
        ax = (d, V((0, 1, 0)), tg)
        st.box(V((MX, -.18, MY)) + d * .1135, .0235, .150, .0042, 0, ax)        # tooth
        st.box(V((MX, -.18, MY)) + d * .0915, .0025, .150, .0072, 0, ax)        # tooth shoe
    so = st.obj("Stator", [M["lam"]], sharp=40); bevel(so, .0006, 1, 40)
    cw = MB()
    for k in range(NSL):
        th = 2 * math.pi * k / NSL
        d = V((math.cos(th), 0, math.sin(th))); tg = V((-math.sin(th), 0, math.cos(th)))
        cw.box(V((MX, -.18, MY)) + d * .114, .020, .149, .0056, 0, (d, V((0, 1, 0)), tg))
    for layer, (rr, span, lift) in enumerate(((.104, 4, .030), (.124, 5, .042))):
        for k in range(NSL):
            th0 = 2 * math.pi * k / NSL + layer * .03
            th1 = th0 + 2 * math.pi * span / NSL
            pts = []
            for i in range(17):
                u = i / 16
                th = mix(th0, th1, u); a = .33 + lift * math.sin(math.pi * u) ** .7
                pts.append(P(rr + .004 * math.sin(math.pi * u), th, a))
            cw.tube(pts, .0042, 8, caps=True, uvlen=False)
    for layer, (rr, span, lift) in enumerate(((.104, 4, .026), (.124, 5, .036))):     # inner end turns
        for k in range(0, NSL, 2):
            th0 = 2 * math.pi * k / NSL; th1 = th0 + 2 * math.pi * span / NSL
            pts = [P(rr, mix(th0, th1, i / 12), .03 - lift * math.sin(math.pi * i / 12) ** .7) for i in range(13)]
            cw.tube(pts, .0042, 6, caps=True, uvlen=False)
    cw.obj("Windings", [M["copper"]], sharp=50)
    # rotor assembly (rotates)
    rot = empty("RotorSpin", (MX, 0, MY))
    key(rot, "rotation_euler", 1, lambda f: -C.rotor_angle(f))
    ro = MB()
    ro.revolve([(-.035, .0845), (-.325, .0845), (-.325, .024), (-.035, .024)], (0, 0, 0), "Y", 96, True)
    ro.obj("Rotor", [M["lam"]], sharp=40, parent=rot)
    mg = MB()
    for k in range(8):
        th = 2 * math.pi * k / 8
        for s_ in (-1, 1):
            a = th + s_ * .16; d = V((math.cos(a), 0, math.sin(a))); tg = V((-math.sin(a), 0, math.cos(a)))
            t2 = (tg * math.cos(s_ * .55) + d * math.sin(s_ * .55)).normalized(); d2 = V((0, 1, 0)).cross(t2) * -1
            mg.box(d * .066 + V((0, -.330, 0)), .0035, .004, .011, 0, (d2, V((0, 1, 0)), t2))
    mg.revolve([(-.326, .086), (-.336, .086), (-.336, .03), (-.326, .03)], (0, 0, 0), "Y", 96, True, m=1)
    mo = mg.obj("Magnets", [M["magnet"], M["alu"]], sharp=40, parent=rot)
    sh = MB(); sh.cyl((0, .16, 0), (0, -.40, 0), .022, n=32)
    sh.cyl((0, -.18, 0), (0, -.195, 0), .036, n=32)
    sh.obj("MotorShaft", [M["shaft"]], sharp=50, parent=rot)
    gp = MB(); gear_mesh(gp, (0, .02, 0), .055, 11, .05); gp.cyl((0, .045, 0), (0, -.005, 0), .028, n=24)
    go = gp.obj("Pinion", [M["steel"]], sharp=30, parent=rot); bevel(go, .0012, 1, 30)
    # field indicator (rotates with the field)
    fe = empty("FieldSpin", (MX, -.372, MY))
    key(fe, "rotation_euler", 1, lambda f: -C.field_angle(f))
    fm = MB(); fm.revolve([(0, .088), (0, .168)], (0, 0, 0), "Y", 96, closed_prof=False)
    fo = fm.obj("FieldDisk", [M["field"]], smooth=True, parent=fe)
    fo.visible_shadow = False
    # ---------------- reduction gears
    na, nb, nc, nd = 11, 33, 14, 42
    phi1 = math.pi  # from pinion towards intermediate (-x)
    g1 = empty("IntSpin", (C.IX1, 0, MY))
    key(g1, "rotation_euler", 1, lambda f: -gear_phase(C.rotor_angle(f), na, nb, phi1))
    gb = MB(); gear_mesh(gb, (0, .02, 0), .165, nb, .05); gear_mesh(gb, (0, .10, 0), .07, nc, .06)
    gb.cyl((0, -.04, 0), (0, .17, 0), .018, n=24, m=1)
    o = gb.obj("IntGears", [M["steel"], M["shaft"]], sharp=30, parent=g1); bevel(o, .0012, 1, 30)
    g2 = empty("FinalSpin", (C.FX, 0, MY))
    def th_small(f): return gear_phase(C.rotor_angle(f), na, nb, phi1)
    key(g2, "rotation_euler", 1, lambda f: -gear_phase(th_small(f), nc, nd, math.pi))
    gf = MB(); gear_mesh(gf, (0, .10, 0), .21, nd, .06)
    gf.cyl((0, -.70, 0), (0, .70, 0), .024, n=24, m=1)
    o = gf.obj("FinalGear", [M["steel"], M["shaft"]], sharp=30, parent=g2); bevel(o, .0012, 1, 30)
    # CV boots on the half shafts (rotate with the final gear)
    bt = MB()
    for sy in (-1, 1):
        for yc in (.30, .62):
            prof = [(sy * (yc - .06 + .12 * i / 24), .030 + .016 * (.5 + .5 * math.cos(i * math.pi / 3))) for i in range(25)]
            if sy < 0: prof = list(reversed(prof))
            bt.revolve(prof, (0, 0, 0), "Y", 32, closed_prof=False)
    bt.obj("CVBoots", [M["boot"]], sharp=70, parent=g2)
    # bearings / housing hints
    br = MB()
    for cx, yy, rr in ((MX, .06, .045), (C.IX1, -.05, .04), (C.IX1, .15, .04), (C.FX, .16, .05), (C.FX, .04, .05)):
        br.revolve([(yy - .012, rr - .012), (yy + .012, rr - .012), (yy + .012, rr), (yy - .012, rr)], (cx, 0, MY), "Y", 48, True)
    br.obj("Bearings", [M["steel"]], sharp=40)
    # front axle + suspension
    sp = MB()
    sp.cyl((C.AXF, -.70, C.WR), (C.AXF, .70, C.WR), .022, n=20)
    for ax in (C.AXF, C.AXR):
        for sd in (-1, 1):
            base = V((ax + .02, sd * .60, .42))
            pts = [base + V((.055 * math.cos(i * .35), .055 * math.sin(i * .35), .38 * i / 125)) for i in range(126)]
            sp.tube(pts, .0075, 8, caps=True, uvlen=False)
            sp.cyl(base + V((0, 0, -.06)), base + V((0, 0, .44)), .018, n=16, m=1)
            dx = 1.0 if ax > 0 else -1.0     # links run away from the drive unit
            sp.cyl(V((ax, sd * .70, C.WR - .04)), V((ax + dx * .32, sd * .30, C.WR - .07)), .012, n=10, m=1)
            sp.cyl(V((ax, sd * .70, C.WR + .12)), V((ax + dx * .28, sd * .34, C.WR + .14)), .011, n=10, m=1)
    sp.obj("Suspension", [M["steel"], M["cast"]], sharp=50)
    # ---------------- inverter (lid removed)
    ix, iy, iz = B(*C.INV)
    inv = MB()
    inv.box((ix, iy, iz + .015), .20, .18, .015)
    inv.box((ix, iy - .175, iz + .085), .20, .005, .07); inv.box((ix, iy + .175, iz + .085), .20, .005, .07)
    inv.box((ix - .195, iy, iz + .085), .005, .18, .07); inv.box((ix + .195, iy, iz + .085), .005, .18, .07)
    for k in range(9):
        for sy in (-1, 1): inv.box((ix - .16 + .04 * k, iy + sy * .188, iz + .08), .004, .008, .055)
    io = inv.obj("InverterHousing", [M["cast"]], sharp=40); bevel(io, .0025, 2, 40)
    pcb = MB(); pcb.box((ix, iy, iz + .034), .18, .16, .003)
    pcb.obj("PCB", [M["pcb"]], sharp=40)
    ig = MB()
    for k in range(3):
        for r in range(2):
            ig.box((ix - .11 + .11 * k, iy - .06 + .12 * r, iz + .05), .040, .035, .013)
    igo = ig.obj("IGBTs", [M["igbt"]], sharp=40); bevel(igo, .002, 2, 40)
    tm = MB()
    for k in range(3):
        for r in range(2):
            for q in range(3): tm.cyl((ix - .13 + .11 * k + .02 * q, iy - .06 + .12 * r, iz + .062), (ix - .13 + .11 * k + .02 * q, iy - .06 + .12 * r, iz + .068), .006, n=12)
    for k in range(3): tm.box((ix - .11 + .11 * k, iy, iz + .072), .012, .15, .003, 1)
    tm.obj("Terminals", [M["chrome"], M["bus"]], sharp=40)
    cp = MB()
    for yy in (-.10, .02): cp.cyl((ix + .13, iy + yy, iz + .037), (ix + .13, iy + yy, iz + .135), .034, n=32)
    cp.obj("Capacitors", [M["cap"]], sharp=40)
    # ---------------- battery pack
    x0, x1, pz, y0, y1 = C.PX0, C.PX1, C.PZ, C.PY0, C.PY1
    cx = (x0 + x1) / 2; lx = x1 - x0
    tr = MB()
    tr.box((cx, 0, y0 + .008), lx / 2 + .04, pz + .04, .008)
    tr.box((cx, -(pz + .03), (y0 + y1) / 2), lx / 2 + .04, .01, (y1 - y0) / 2)
    tr.box((cx, (pz + .03), (y0 + y1) / 2), lx / 2 + .04, .01, (y1 - y0) / 2)
    tr.box((x0 - .03, 0, (y0 + y1) / 2), .01, pz + .04, (y1 - y0) / 2)
    tr.box((x1 + .03, 0, (y0 + y1) / 2), .01, pz + .04, (y1 - y0) / 2)
    for k in range(4): tr.box((x0 + .345 * (k + 1) + .0, 0, y0 + .03), .008, pz, .02)
    to = tr.obj("PackTray", [M["alu"]], sharp=40); bevel(to, .003, 2, 40)
    md = MB(); ce = MB(); bb = MB()
    for mx in range(5):
        for mz in range(2):
            mx0 = x0 + .03 + mx * .345; mz0 = (.02 if mz else -pz + .02); mxl, mzl = .32, pz - .04
            md.box((mx0 + mxl / 2, -(mz0 + mzl / 2), y0 + .022), mxl / 2, mzl / 2, .008)
            md.box((mx0 + .006, -(mz0 + mzl / 2), y0 + .07), .006, mzl / 2, .055)
            md.box((mx0 + mxl - .006, -(mz0 + mzl / 2), y0 + .07), .006, mzl / 2, .055)
            for ci in range(6):
                for cj in range(11):
                    x = mx0 + .035 + ci * .05; z = mz0 + .03 + cj * .054
                    ce.cyl((x, -z, y0 + .030), (x, -z, y0 + .128), .0205, n=16, m=0)
                    ce.cyl((x, -z, y0 + .128), (x, -z, y0 + .134), .0145, n=16, m=1)
            for cj in range(11):
                z = mz0 + .03 + cj * .054
                bb.box((mx0 + mxl / 2, -z, y0 + .137), mxl / 2 - .015, .007, .0022)
            bb.box((mx0 + mxl / 2, -(mz0 + .005), y0 + .14), mxl / 2 - .01, .006, .004)
    mo2 = md.obj("Modules", [M["module"]], sharp=40); bevel(mo2, .002, 2, 40)
    ce.obj("Cells", [M["cell"], M["celltop"]], sharp=50)
    bb.obj("Busbars", [M["bus"]], sharp=40)
    jb = MB(); jb.box(B(x0 - .07, .23, .35), .035, .15, .045)
    jo = jb.obj("JunctionBox", [M["blackplast"]], sharp=40); bevel(jo, .004, 2, 40)
    # ---------------- onboard charger + charge port
    ox, oy, oz = B(*C.OBCC)
    ob = MB(); ob.box((ox, oy, oz), .14, .13, .05)
    for k in range(7): ob.box((ox - .12 + .04 * k, oy, oz + .058), .004, .12, .01)
    oo = ob.obj("OnboardCharger", [M["cast"]], sharp=40); bevel(oo, .003, 2, 40)
    # ---------------- HV cables (orange) + low-voltage
    hv = MB()
    for z in (.30, .40): hv.tube([B(*p) for p in C.cDC(z)], .017, 14)
    for k in range(3): hv.tube([B(*p) for p in C.cPh(k)], .013, 12)
    hv.tube([B(*p) for p in C.cPortObc()], .012, 12)
    hv.tube([B(*p) for p in C.cObcPack()], .014, 12)
    hv.tube([B(*p) for p in C.cPortPack()], .018, 14)
    hv.obj("HVCables", [M["hv"]], sharp=80)
    fe2 = MB()
    for pts in ([C.cDC(.30)[0], C.cDC(.30)[-1]], [C.cDC(.40)[0], C.cDC(.40)[-1]], [C.cPortPack()[-1]], [C.cObcPack()[-1]]):
        for p in pts:
            q = V(B(*p)); fe2.cyl(q + V((-.02, 0, 0)), q + V((.02, 0, 0)), .024, n=20)
    fe2.obj("Ferrules", [M["alu"]], sharp=40)

def build_port(M, body):
    px, py, pzp = B(*C.PORT)
    hit, nn = raycast(body, (px, -3.0, pzp), (0, 1, 0))
    if hit is None: hit, nn = V((px, py, pzp)), V((0, -1, 0))
    print("PORT surface hit (Blender):", tuple(round(v, 4) for v in hit), "normal", tuple(round(v, 3) for v in nn))
    pm = MB()
    pm.cyl(hit + nn * .004, hit - nn * .03, .052, n=40)
    pt = pm.obj("PortSocket", [M["blackplast"]], sharp=40)
    pins = MB()
    for k in range(7):
        a = 2 * math.pi * k / 7
        q = hit + nn * .005 + V((.024 * math.cos(a), 0, .024 * math.sin(a)))
        pins.cyl(q, q - nn * .012, .0055, n=12)
    pins.cyl(hit + nn * .0045 + V((0, 0, -.06)), hit + nn * .0045 + V((0, 0, -.064)), .03, n=24, m=1)
    pins.obj("PortPins", [M["darkglass"], M["led_port"]], sharp=40)
    hinge = empty("PortFlap", hit + nn * .006 + V((.055, 0, 0)))
    key(hinge, "rotation_euler", 2, lambda f: math.radians(100) * ease(45.1, 45.5, T(f)) * (1 - ease(57.0, 57.5, T(f))))
    fl = MB(); fl.box(V((-.055, 0, -.02)), .055, .003, .065)
    flo = fl.obj("FlapDoor", [M["paint"]], sharp=40, parent=hinge); bevel(flo, .0015, 2, 40)
    return hit, nn

# ------------------------------------------------------------------ chargers (generic, no branding)
def plug_mesh(mb, scale, dc):
    s = scale
    mb.cyl((0, -.02 * s, 0), (0, .07 * s, 0), .042 * s, n=40)                 # head (axis +Y = into the port)
    mb.cyl((0, .068 * s, 0), (0, .074 * s, 0), .036 * s, n=40, m=1)
    if dc:
        mb.cyl((0, .0, -.075 * s), (0, .066 * s, -.075 * s), .032 * s, n=32)
    hb = V((0, -.06 * s, .055 * s))
    mb.box(hb, .028 * s, .07 * s, .036 * s, 0, (V((1, 0, 0)), V((0, math.cos(.5), math.sin(.5))), V((0, -math.sin(.5), math.cos(.5)))))
    mb.cyl(hb + V((0, -.075 * s, .045 * s)), hb + V((0, -.12 * s, .07 * s)), .02 * s, .012 * s, n=20)
def build_chargers(M, port_hit, port_n):
    sets = {}
    def _station(name, base0, dc):     # a function so every closure below binds this station's values
        root = empty(f"{name}Station", base0)
        on = (lambda f: 0.0 if 44.6 <= T(f) <= 50.86 else 1.0) if not dc else (lambda f: 0.0 if 50.86 <= T(f) <= 57.6 else 1.0)
        f_ref = int(48 * FPS) if not dc else int(53 * FPS)
        key(root, "location", 0, lambda f, x0=base0[0], fr=f_ref: x0 - (C.ang_at(f) - C.ang_at(fr)) * C.WR)
        parts = []
        if not dc:
            m1 = MB(); m1.box((0, 0, .55), .045, .045, .55); m1.box((0, 0, .015), .16, .12, .015)
            po = m1.obj("ACPost", [M["cabinet"]], sharp=40, parent=root); bevel(po, .006, 3, 40); parts.append(po)
            m2 = MB(); m2.box((.07, 0, 1.18), .065, .16, .21)
            wb = m2.obj("ACWallbox", [M["whiteplast"]], sharp=40, parent=root); bevel(wb, .03, 4, 40); parts.append(wb)
            m3 = MB(); m3.box((.137, 0, 1.20), .002, .12, .15)
            parts.append(m3.obj("ACGlass", [M["darkglass"]], sharp=40, parent=root))
            m4 = MB(); m4.box((.140, 0, 1.33), .003, .07, .006)
            parts.append(m4.obj("ACLed", [M["led_ac"]], sharp=40, parent=root))
            holster = V((.10, .16, 1.02)); outlet = V((.07, .0, .96))
        else:
            m1 = MB(); m1.box((0, 0, .90), .23, .30, .90)
            cab = m1.obj("DCCabinet", [M["cabinet"]], sharp=40, parent=root); bevel(cab, .02, 4, 40); parts.append(cab)
            m2 = MB(); m2.box((0, -.303, .9), .20, .004, .80); m2.box((0, .303, .9), .20, .004, .80)
            parts.append(m2.obj("DCSidePanels", [M["carbon"]], sharp=40, parent=root))
            m3 = MB()
            sx = .232
            v0 = m3.vert((sx, -.20, 1.12)); v1 = m3.vert((sx, .20, 1.12)); v2 = m3.vert((sx, .20, 1.42)); v3 = m3.vert((sx, -.20, 1.42))
            m3.face((v0, v1, v2, v3), 0, [(0, 0), (1, 0), (1, 1), (0, 1)])
            parts.append(m3.obj("DCScreen", [M["screen"]], smooth=False, parent=root))
            m4 = MB(); m4.box((.233, 0, 1.68), .004, .24, .012)
            parts.append(m4.obj("DCLed", [M["led_dc"]], sharp=40, parent=root))
            m5 = MB(); m5.box((.236, .23, .95), .02, .05, .09)
            parts.append(m5.obj("DCHolster", [M["blackplast"]], sharp=40, parent=root))
            holster = V((.27, .23, 1.02)); outlet = V((.18, -.25, 1.80))
        # plug: rest pose at holster (pointing down, into the holster), animated to the port
        plug = empty(f"{name}Plug", base0)
        sc = 1.25 if dc else 1.0
        pm = MB(); plug_mesh(pm, sc, dc)
        po = pm.obj(f"{name}PlugBody", [M["blackplast"], M["alu"]], sharp=40, parent=plug); bevel(po, .003, 2, 40); parts.append(po)
        q_port = V((0, 1, 0)).rotation_difference(-port_n)
        p_port = port_hit - port_n * .045 * sc
        q_hol = V((0, 1, 0)).rotation_difference(V((0, 0, -1)))
        fn_u = C.dcplug_at if dc else C.acplug_at
        def pose(f, root_x0=base0, fr=f_ref, holster=holster, fn_u=fn_u):
            u = fn_u(T(f)); u = u * u * (3 - 2 * u)
            rx = root_x0[0] - (C.ang_at(f) - C.ang_at(fr)) * C.WR
            ph = V((rx, root_x0[1], root_x0[2])) + holster
            p = ph.lerp(p_port, u) + V((0, 0, .25 * math.sin(math.pi * u)))
            q = q_hol.slerp(q_port, u)
            return p, q
        for i in range(3): key(plug, "location", i, lambda f, i=i: pose(f)[0][i])
        plug.rotation_mode = "QUATERNION"
        prev = [None]
        def qcomp(f, i):
            q = pose(f)[1]
            return q[i]
        for i in range(4): key(plug, "rotation_quaternion", i, lambda f, i=i: qcomp(f, i))
        # cable: bezier from the outlet to the plug's tail, hooks for the sag point and the plug end
        cu = bpy.data.curves.new(f"{name}Cable", "CURVE"); cu.dimensions = "3D"
        cu.bevel_depth = .016 * sc; cu.bevel_resolution = 4; cu.resolution_u = 24
        sp_ = cu.splines.new("BEZIER"); sp_.bezier_points.add(2)
        f0 = int(46.5 * FPS) if not dc else int(52 * FPS)
        p_t, q_t = pose(f0)
        tail_local = V((0, -.18 * sc, .12 * sc))
        tail = p_t + q_t @ tail_local
        out_w = V(base0) + outlet
        rx0 = base0[0] - (C.ang_at(f0) - C.ang_at(f_ref)) * C.WR
        out_w.x = rx0 + outlet.x
        mid = (out_w + tail) * .5; mid.z = max(.03, min(out_w.z, tail.z) - .9)
        bp = sp_.bezier_points
        bp[0].co = out_w; bp[0].handle_left = out_w + V((0, 0, .25)); bp[0].handle_right = out_w - V((0, 0, .35))
        bp[1].co = mid; bp[1].handle_left = mid + (out_w - tail).normalized() * .45; bp[1].handle_right = mid - (out_w - tail).normalized() * .45
        tdir = q_t @ V((0, -.6, .55)).normalized()
        bp[2].co = tail; bp[2].handle_left = tail + tdir * .35; bp[2].handle_right = tail - tdir * .1
        cob = bpy.data.objects.new(f"{name}Cable", cu); COLL.objects.link(cob)
        cu.materials.append(M["cable_ac"] if not dc else M["cable_dc"])
        # hooks: point 0 follows the station root, point 1 a sag empty, point 2 the plug
        sag = empty(f"{name}Sag", mid)
        def sag_pos(f, i):
            p, q = pose(f); tl = p + q @ tail_local
            rx = base0[0] - (C.ang_at(f) - C.ang_at(f_ref)) * C.WR
            o = V((rx + outlet.x, base0[1] + outlet.y, base0[2] + outlet.z))
            m_ = (o + tl) * .5; m_.z = max(.03, min(o.z, tl.z) - .9)
            return m_[i]
        for i in range(3): key(sag, "location", i, lambda f, i=i: sag_pos(f, i))
        for idx, tgt in ((0, root), (1, sag), (2, plug)):
            hk = cob.modifiers.new(f"hook{idx}", "HOOK"); hk.object = tgt
            hk.vertex_indices_set([idx * 3, idx * 3 + 1, idx * 3 + 2])
        # bind: put the hook targets at their frame-f0 pose, then store the inverse matrices
        root.location.x = rx0; sag.location = mid; plug.location = p_t; plug.rotation_quaternion = q_t
        bpy.context.view_layer.update()
        for hk in cob.modifiers:
            hk.matrix_inverse = hk.object.matrix_world.inverted()
        parts.append(cob)
        for p in parts:
            key(p, "hide_render", 0, on, "CONSTANT")
        sets[name] = (root, plug, cob)
    _station("AC", B(*C.ACPOST), False)
    _station("DC", B(*C.DCPOST), True)
    return sets

# ------------------------------------------------------------------ energy flows
def build_flows(M):
    PH = [(1.0, .36, .25, 1), (.36, 1.0, .5, 1), (.36, .58, 1.0, 1)]
    GOLD = (1.0, .66, .18, 1); GREEN = (.25, 1.0, .45, 1); CYAN = (.25, .85, 1.0, 1); WARM = (1.0, .80, .45, 1)
    fr = lambda f: C.fregen_at(T(f)); fd = lambda f: C.fdrive_at(T(f))
    # integrated phase (pulses per metre * speed): forward when driving, backward when regenerating
    cache = {}
    def phase(speed, kind):
        k = (speed, kind)
        if k not in cache:
            acc = 0.0; arr = []
            for f in range(0, C.NF + 4):
                t = T(f)
                if kind == "dr": v = speed * (C.fdrive_at(t) - C.fregen_at(t))
                elif kind == "ac": v = speed * C.fac_at(t)
                else: v = speed * C.fdc_at(t)
                acc += v / FPS; arr.append(acc)
            cache[k] = arr
        arr = cache[k]; return lambda f: arr[min(max(f, 0), len(arr) - 1)]
    def flow(name, pts, r, ca, cb, amt, ph, mixf, dens=7.0, strength=7.0):
        m = M_flow(name, ca, cb, amt, ph, mixf, dens, strength)
        mb = MB(); mb.tube(pts, r, 10); o = mb.obj(name, [m], smooth=True)
        o.visible_shadow = False
        return o
    drive_amt = lambda f: max(fd(f), fr(f))
    x0 = C.PX0
    pDC = [B(.85, .30, .30), B(x0 + .04, .30, .30)] + [B(*p) for p in C.cDC(.30)]
    pDCn = [B(*p) for p in reversed(C.cDC(.40))] + [B(x0 + .04, .30, .40), B(.85, .30, .40)]
    flow("FlowDCp", pDC, .024, GOLD, GREEN, drive_amt, phase(6.0, "dr"), fr)
    flow("FlowDCn", pDCn, .024, GOLD, GREEN, lambda f: .7 * drive_amt(f), phase(6.0, "dr"), fr)
    for k in range(3):
        flow(f"FlowPh{k}", [B(*p) for p in C.cPh(k)], .019, PH[k], GREEN, drive_amt, phase(5.0 + .7 * k, "dr"), fr, 9.0)
    MX, MY = C.MX, C.MY
    for sd in (1, -1):
        pts = [B(MX, MY + .0, .40), B(MX, MY, -.02), B(C.IX1, MY + .0, -.02), B(C.IX1, MY, -.10), B(C.FX, MY, -.10), B(C.FX, MY, sd * .74)]
        dense = []
        for a, b in zip(pts[:-1], pts[1:]):
            for i in range(12): dense.append(V(a).lerp(V(b), i / 12))
        dense.append(V(pts[-1]))
        flow(f"FlowMech{sd:+d}", dense, .032, WARM, GREEN, drive_amt, phase(4.0, "dr"), fr, 6.0, 6.0)
    fac = lambda f: C.fac_at(T(f)); fdc = lambda f: C.fdc_at(T(f))
    flow("FlowPortObc", [B(*p) for p in C.cPortObc()], .019, CYAN, CYAN, fac, phase(4.0, "ac"), lambda f: 0.0, 9.0)
    flow("FlowObcPack", [B(*p) for p in C.cObcPack()], .021, GOLD, GOLD, fac, phase(4.0, "ac"), lambda f: 0.0, 8.0)
    flow("FlowPortPack", [B(*p) for p in C.cPortPack()], .026, GOLD, GOLD, fdc, phase(9.0, "dc"), lambda f: 0.0, 8.0, 9.0)
    # plug cables: rubber with travelling pulses (Generated.x runs 0..1 along the curve)
    for nm, colr, fnamt, ph in (("cable_ac", CYAN, fac, phase(.6, "ac")), ("cable_dc", GOLD, fdc, phase(1.3, "dc"))):
        g = G(nm.upper()); t = g.tex("rubber", 1.0, "Generated", "FLAT")
        t["mapping"].inputs["Scale"].default_value = (40.0, 2.0, 1.0)
        b = g.bsdf(**{"Base Color": g.mixc(t["color"], (.22, .22, .23, 1), 1.0, "MULTIPLY"), "Roughness": g.remap(t["rough"], 0, 1, .4, .65)})
        g.L.new(g.nmap(t["normal"], .5), b.inputs["Normal"])
        u = g.sep(g.tc().outputs["Generated"])[0]
        p = g.keyval("phase", ph); a = g.keyval("amt", fnamt)
        x = g.math("SUBTRACT", g.math("MULTIPLY", u, 22.0), p)
        wave = g.math("POWER", g.math("ADD", g.math("MULTIPLY", g.math("SINE", g.math("MULTIPLY", x, 2 * math.pi)), .5), .5), 6.0)
        g.set(b.inputs["Emission Color"], colr)
        g.set(b.inputs["Emission Strength"], g.math("MULTIPLY", wave, g.math("MULTIPLY", a, 9.0)))
        M[nm] = g.finish(b.outputs[0])

# ------------------------------------------------------------------ world, lights, camera, render
def build_world():
    w = bpy.data.worlds.new("World"); SC.world = w; w.use_nodes = True
    nt = w.node_tree; N = nt.nodes; L = nt.links; N.clear()
    out = N.new("ShaderNodeOutputWorld")
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, math.radians(110))
    L.new(tc.outputs["Generated"], mp.inputs["Vector"])
    env = N.new("ShaderNodeTexEnvironment")
    hp = os.path.join(ASSETS, "hdri", "studio_small_04.hdr")
    if os.path.exists(hp): env.image = bpy.data.images.load(hp)
    L.new(mp.outputs["Vector"], env.inputs["Vector"])
    bg = N.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 1.0; L.new(env.outputs["Color"], bg.inputs["Color"])
    # what the camera sees directly: a dark studio void with a soft top glow
    grad = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], grad.inputs[0])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -.1; mr.inputs["From Max"].default_value = .8
    mr.inputs["To Min"].default_value = .0025; mr.inputs["To Max"].default_value = .012; L.new(grad.outputs[2], mr.inputs["Value"])
    bg2 = N.new("ShaderNodeBackground"); L.new(mr.outputs["Result"], bg2.inputs["Strength"]); bg2.inputs["Color"].default_value = (.75, .82, 1.0, 1)
    lp = N.new("ShaderNodeLightPath")
    ms = N.new("ShaderNodeMixShader"); L.new(lp.outputs["Is Camera Ray"], ms.inputs[0]); L.new(bg.outputs[0], ms.inputs[1]); L.new(bg2.outputs[0], ms.inputs[2])
    L.new(ms.outputs[0], out.inputs["Surface"])

def area(name, loc, rot, sx, sy, power, col=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA"); ld.shape = "RECTANGLE"; ld.size = sx; ld.size_y = sy; ld.energy = power; ld.color = col
    try: ld.spread = math.radians({"KeySoftbox": 65, "BackStrip": 45, "FrontStrip": 45}.get(name, 60))
    except Exception: pass
    o = bpy.data.objects.new(name, ld); COLL.objects.link(o); o.location = loc; o.rotation_euler = rot
    o.visible_camera = False
    return o

def build_lights():
    area("KeySoftbox", (0.2, 0, 4.6), (0, 0, 0), 5.5, 2.4, 520, (1.0, .97, .93))
    area("RimL", (-.5, -4.2, 1.9), (math.radians(68), 0, 0), 7.0, .5, 520, (.86, .92, 1.0))
    area("RimR", (-.5, 4.2, 1.9), (math.radians(-68), 0, 0), 7.0, .5, 420, (.86, .92, 1.0))
    area("BackStrip", (-5.0, 0, 2.4), (0, math.radians(-62), 0), .5, 4.0, 90, (1.0, .9, .8))
    area("FrontStrip", (5.0, 0, 2.4), (0, math.radians(62), 0), .5, 4.0, 50, (.9, .95, 1.0))

def build_floor(M):
    mb = MB(); s = 40
    a = mb.vert((-s, -s, 0)); b = mb.vert((s, -s, 0)); c = mb.vert((s, s, 0)); d = mb.vert((-s, s, 0)); mb.face((a, b, c, d))
    mb.obj("Floor", [M["floor"]], smooth=False)

def build_camera():
    cd = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cd); COLL.objects.link(cam); SC.camera = cam
    cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36.0
    cd.dof.use_dof = True; cd.dof.aperture_blades = 7; cd.dof.aperture_ratio = 1.0
    cam.rotation_mode = "QUATERNION"
    qs = {}
    prev = None
    for f in FR:
        eye, aim, fov, dist = C.camera(f)
        q = (V(aim) - V(eye)).to_track_quat("-Z", "Y")
        if prev is not None and q.dot(prev) < 0: q.negate()
        qs[f] = (eye, q, fov, dist); prev = q
    for i in range(3): key(cam, "location", i, lambda f, i=i: qs[f][0][i])
    for i in range(4): key(cam, "rotation_quaternion", i, lambda f, i=i: qs[f][1][i])
    key(cd, "lens", 0, lambda f: 18.0 / math.tan(math.radians(qs[f][2]) / 2))
    key(cd, "dof.focus_distance", 0, lambda f: qs[f][3])
    key(cd, "dof.aperture_fstop", 0, lambda f: min(6.0, max(2.4, 1.3 + .62 * qs[f][3])))
    return cam

def setup_render():
    r = SC.render; cy = SC.cycles
    r.engine = "CYCLES"; cy.device = "CPU"
    r.resolution_x = W; r.resolution_y = H; r.resolution_percentage = RSCALE
    r.fps = FPS; SC.frame_start = FIRST; SC.frame_end = FIRST + COUNT - 1
    cy.samples = SAMPLES; cy.use_adaptive_sampling = True; cy.adaptive_threshold = float(os.environ.get("ATHRESH", .05)); cy.adaptive_min_samples = 12
    cy.use_denoising = DENOISE
    if DENOISE:
        try: cy.denoiser = "OPENIMAGEDENOISE"; cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"; cy.denoising_prefilter = "ACCURATE"
        except Exception as e: print("denoiser:", e)
    cy.max_bounces = 5; cy.diffuse_bounces = 2; cy.glossy_bounces = 2; cy.transmission_bounces = 2
    cy.transparent_max_bounces = 16; cy.volume_bounces = 0
    cy.caustics_reflective = False; cy.caustics_refractive = False; cy.blur_glossy = 1.5
    cy.sample_clamp_indirect = 3.0; cy.sample_clamp_direct = 0.0; cy.use_animated_seed = True
    try: cy.use_light_tree = False
    except Exception: pass
    r.use_motion_blur = MBLUR; r.motion_blur_shutter = .5
    r.use_persistent_data = True
    r.film_transparent = False
    try:
        SC.view_settings.view_transform = "AgX"
        for lk in ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - Punchy"):
            try: SC.view_settings.look = lk; break
            except Exception: pass
    except Exception as e: print("view transform:", e)
    SC.view_settings.exposure = 0.0
    key(SC, "view_settings.exposure", 0, lambda f: -7.0 * (1 - abs(T(f) - 50.86) / .22) if abs(T(f) - 50.86) < .22 else 0.0)
    r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGB"; r.image_settings.color_depth = "8"
    r.filepath = os.path.join(OUTDIR, "f_#####")
    os.makedirs(OUTDIR, exist_ok=True)
    try: r.threads_mode = "AUTO"
    except Exception: pass
    # compositor: gentle bloom on the emissive energy flows + lights
    SC.use_nodes = True; nt = SC.node_tree; nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers"); comp = nt.nodes.new("CompositorNodeComposite")
    gl = nt.nodes.new("CompositorNodeGlare")
    try: gl.glare_type = "BLOOM"
    except Exception: gl.glare_type = "FOG_GLOW"
    gl.glare_type = "FOG_GLOW"; gl.quality = "HIGH"; gl.threshold = 6.0; gl.mix = -.9
    try: gl.size = 6
    except Exception: pass
    nt.links.new(rl.outputs["Image"], gl.inputs["Image"]); nt.links.new(gl.outputs["Image"], comp.inputs["Image"])

# ------------------------------------------------------------------ build
M = build_materials()
build_flows(M)
for m_ in bpy.data.materials:
    try: m_.cycles.emission_sampling = "NONE"
    except Exception: pass
build_world(); build_lights(); build_floor(M)
body = build_body(M); body_details(M, body)
xray_visibility([bpy.data.objects[n] for n in ("Body", "Mirrors", "ArchLiner", "ArchLip")])
build_wheels(M); build_drivetrain(M)
port_hit, port_n = build_port(M, body)
build_chargers(M, port_hit, port_n)
build_camera()
setup_render()
bake_keys()
SC.frame_set(FIRST)
print(f"scene built in {time.time() - T0:.1f}s: {len(bpy.data.objects)} objects; frames {FIRST}..{FIRST + COUNT - 1}")
if os.environ.get("SAVE_BLEND"): bpy.ops.wm.save_as_mainfile(filepath=os.environ["SAVE_BLEND"])
if os.environ.get("NO_RENDER") != "1":
    t1 = time.time()
    for f in range(FIRST, FIRST + COUNT):
        tf = time.time()
        SC.frame_set(f)
        SC.cycles.samples = SAMPLES_CLOSE if C.camera(f)[3] < 2.2 else SAMPLES
        SC.render.filepath = os.path.join(OUTDIR, f"f_{f:05d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"frame {f} spp {SC.cycles.samples} {time.time() - tf:.1f}s", flush=True)
    print(f"rendered {COUNT} frames in {time.time() - t1:.1f}s ({(time.time() - t1) / max(COUNT, 1):.1f}s/frame)")
