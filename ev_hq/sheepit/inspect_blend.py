"""blender -b -Y FILE.blend -P inspect_blend.py : lists anything that would need python at render time."""
import bpy
SC = bpy.context.scene
drv = 0
for attr in dir(bpy.data):
    coll = getattr(bpy.data, attr, None)
    if not isinstance(coll, bpy.types.bpy_prop_collection): continue
    try: items = list(coll)
    except Exception: continue
    for idb in items:
        for t in (idb, getattr(idb, "node_tree", None)):
            ad = getattr(t, "animation_data", None) if t is not None else None
            if ad and ad.drivers: drv += len(ad.drivers)
print("INSPECT drivers", drv, "texts", len(bpy.data.texts), "actions", len(bpy.data.actions),
      "unpacked", [i.name for i in bpy.data.images if i.source == "FILE" and not i.packed_file],
      "packed", sum(1 for i in bpy.data.images if i.packed_file),
      "frames", SC.frame_start, SC.frame_end, "res", SC.render.resolution_x, SC.render.resolution_y, SC.render.resolution_percentage,
      "spp", SC.cycles.samples, "denoise", SC.cycles.use_denoising, SC.cycles.denoiser, "view", SC.view_settings.view_transform, SC.view_settings.look,
      "mblur", SC.render.use_motion_blur, "dof", SC.camera.data.dof.use_dof, "fmt", SC.render.image_settings.file_format,
      SC.render.image_settings.color_depth, "transparent", SC.render.film_transparent, "comp", SC.use_nodes,
      "libs", len(bpy.data.libraries), "objects", len(bpy.data.objects))
