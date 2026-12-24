#!/usr/bin/env python3
"""Downloads the CC0 textures + HDRI used by scene.py (Poly Haven API + ambientCG) into ASSET_DIR.
Layout: ASSET_DIR/<key>/{color,rough,normal,metal}.jpg  and ASSET_DIR/hdri/<name>.hdr
Idempotent (skips files already present). Usage: assets.py ASSET_DIR"""
import json, os, sys, urllib.request, zipfile, io, time

ACG = {  # key: (ambientCG id, resolution)
    "alu_brushed": ("Metal009", "2K"),
    "steel": ("Metal011", "1K"),
    "steel_blue": ("Metal032", "1K"),
    "copper": ("Metal035", "1K"),
    "copper_bus": ("Metal047A", "1K"),
    "rubber": ("Rubber004", "2K"),
    "plastic_dark": ("Plastic006", "1K"),
    "plastic_white": ("Plastic010", "1K"),
    "carbon": ("Fabric004", "1K"),
    "leather": ("Leather037", "1K"),
}
PH_TEX = {"floor": ("garage_floor", "2k")}
PH_HDRI = [("studio_small_04", "2k")]
UA = {"User-Agent": "designere-render/1.0 (+github actions)"}

def get(url, tries=4, fatal=True):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45) as r:
                return r.read()
        except Exception as e:
            print("retry", url, e, file=sys.stderr); time.sleep(2 + 5 * i)
    if fatal: raise SystemExit("download failed: " + url)
    return None

def main(D):
    os.makedirs(D, exist_ok=True)
    for key, (aid, res) in ACG.items():
        out = os.path.join(D, key)
        if os.path.exists(os.path.join(out, "color.jpg")): continue
        os.makedirs(out, exist_ok=True)
        data = None
        for r_ in (res, "1K" if res != "1K" else "2K"):
            data = get(f"https://ambientcg.com/get?file={aid}_{r_}-JPG.zip", fatal=False)
            if data: break
        if not data: raise SystemExit("download failed: ambientCG " + aid)
        z = zipfile.ZipFile(io.BytesIO(data))
        for n in z.namelist():
            low = n.lower()
            for tag, dst in (("_color", "color"), ("_roughness", "rough"), ("_normalgl", "normal"), ("_metalness", "metal")):
                if tag in low and low.endswith(".jpg"):
                    open(os.path.join(out, dst + ".jpg"), "wb").write(z.read(n))
        print("acg", key, aid, sorted(os.listdir(out)))
    for key, (pid, res) in PH_TEX.items():
        out = os.path.join(D, key)
        if os.path.exists(os.path.join(out, "color.jpg")): continue
        os.makedirs(out, exist_ok=True)
        files = json.loads(get(f"https://api.polyhaven.com/files/{pid}"))
        for src, dst in (("Diffuse", "color"), ("Rough", "rough"), ("nor_gl", "normal")):
            open(os.path.join(out, dst + ".jpg"), "wb").write(get(files[src][res]["jpg"]["url"]))
        print("polyhaven", key, pid, sorted(os.listdir(out)))
    os.makedirs(os.path.join(D, "hdri"), exist_ok=True)
    for pid, res in PH_HDRI:
        p = os.path.join(D, "hdri", pid + ".hdr")
        if os.path.exists(p): continue
        files = json.loads(get(f"https://api.polyhaven.com/files/{pid}"))
        open(p, "wb").write(get(files["hdri"][res]["hdr"]["url"]))
        print("hdri", pid, os.path.getsize(p))

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".assets"))
