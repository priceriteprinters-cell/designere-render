"""Builds the scene with src/scene.py (no render) and saves a self-contained, script-free .blend for SheepIt.
usage: blender -b -noaudio -P sheepit/make_blend.py -- FIRST COUNT SCRATCHDIR OUT.blend
Video frame v (FIRST..FIRST+COUNT-1) becomes blend frame v - FIRST + 1 (so 0..149 -> 1..150).
Everything animated in scene.py is already plain keyframes (bake_keys); here we shift them, keyframe the per-frame
sample count, strip any python (texts, drivers, handlers), pack every image and save."""
import bpy, os, sys, runpy, math
argv = sys.argv[sys.argv.index("--") + 1:]
FIRST, COUNT, OUT = int(argv[0]), int(argv[1]), argv[3]
os.environ["NO_RENDER"] = "1"; os.environ.pop("SAVE_BLEND", None)
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(os.path.dirname(HERE), "src")
runpy.run_path(os.path.join(SRC, "scene.py"), run_name="__main__")
sys.path.insert(0, SRC); import common as C
SC = bpy.context.scene
SHIFT = 1 - FIRST
# 1) shift every keyframe (objects, data, node trees, scene) so video frame FIRST lands on blend frame 1
nk = 0
for act in bpy.data.actions:
    for fc in act.fcurves:
        for kp in fc.keyframe_points:
            kp.co.x += SHIFT; kp.handle_left.x += SHIFT; kp.handle_right.x += SHIFT; nk += 1
        fc.update()
print(f"shifted {nk} keys in {len(bpy.data.actions)} actions by {SHIFT}")
# 2) per-frame samples (scene.py sets them in its python render loop) -> CONSTANT keys on cycles.samples
SP = int(os.environ.get("SAMPLES", 32)); SPC = int(os.environ.get("SAMPLES_CLOSE", 24))
vals = [SPC if C.camera(v)[3] < 2.2 else SP for v in range(FIRST, FIRST + COUNT)]
SC.cycles.samples = vals[0]
if len(set(vals)) > 1:
    for i, s in enumerate(vals):
        SC.cycles.samples = s; SC.cycles.keyframe_insert("samples", frame=i + 1)
    for fc in SC.animation_data.action.fcurves:
        if fc.data_path.endswith("samples"):
            for kp in fc.keyframe_points: kp.interpolation = "CONSTANT"
    SC.cycles.samples = vals[0]
print("samples per frame:", sorted(set(vals)))
# 3) frame range / output
SC.frame_start = 1; SC.frame_end = COUNT; SC.frame_current = 1; SC.frame_step = 1
r = SC.render
r.filepath = "//frames/f_#####"
r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGB"; r.image_settings.color_depth = "8"
r.film_transparent = False; r.use_file_extension = True
# 4) no python at render time
for t in list(bpy.data.texts): bpy.data.texts.remove(t)
ndrv = 0
for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.node_groups, bpy.data.cameras,
             bpy.data.lights, bpy.data.curves, bpy.data.worlds, bpy.data.scenes, bpy.data.shape_keys):
    for idb in coll:
        targets = [idb] + ([idb.node_tree] if getattr(idb, "node_tree", None) else [])
        for t in targets:
            ad = t.animation_data
            if ad and ad.drivers:
                ndrv += len(ad.drivers)
                for d in list(ad.drivers): ad.drivers.remove(d)
for hl in (bpy.app.handlers.frame_change_pre, bpy.app.handlers.frame_change_post, bpy.app.handlers.render_pre,
           bpy.app.handlers.render_post, bpy.app.handlers.load_post):
    hl.clear()
print("drivers removed:", ndrv)
# 5) pack all external data
bpy.ops.file.pack_all()
unp = [i.name for i in bpy.data.images if i.source == "FILE" and not i.packed_file]
print("images:", [(i.name, tuple(i.size)) for i in bpy.data.images], "unpacked:", unp)
assert not unp, unp
SC.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True, relative_remap=True)
print("saved", OUT, os.path.getsize(OUT))
