"""
generate_pip_short.py
------------------------------------------------------------
Complete procedural 60-second vertical (1080x1920, 24fps)
3D Pixar-inspired Blender animated short:
"The Little Courier & The Golden Seed"

Compatible with Blender 3.6, 4.x, and 5.x (safe API wrappers).

Usage examples:
  # 1. Fast visual check (renders 8 preview PNGs, one per scene)
  blender --background --python generate_pip_short.py -- --mode preview --engine auto --scale 50

  # 2. Save only the editable .blend file
  blender --background --python generate_pip_short.py -- --mode blend_only

  # 3. Render full 60-second MP4 video (1440 frames)
  blender --background --python generate_pip_short.py -- --mode final --engine eevee --samples 32 --scale 100

  # 4. Render high-quality Cycles MP4 video (GPU strongly recommended)
  blender --background --python generate_pip_short.py -- --mode final --engine cycles --samples 48 --scale 100
"""

import argparse
import math
import os
import random
import sys

import bpy
from mathutils import Vector, Euler

# ---------------------------------------------------------------------------
# GLOBAL STORY & TIMING CONSTANTS (60s @ 24 fps = 1440 frames)
# ---------------------------------------------------------------------------
FPS = 24
WIDTH = 1080
HEIGHT = 1920
TOTAL_FRAMES = 1440

SCENES = [
    # (index, name, start_frame, end_frame, origin_x)
    (0, "S1_RainyAlley",     1,    168,  0.0),
    (1, "S2_Balcony",        169,  360,  60.0),
    (2, "S3_LanternMarket",  361,  552,  120.0),
    (3, "S4_MossTunnel",     553,  744,  180.0),
    (4, "S5_BambooForest",   745,  960,  240.0),
    (5, "S6_CloudStairs",    961,  1176, 300.0),
    (6, "S7_Greenhouse",     1177, 1320, 360.0),
    (7, "S8_SunriseFinale",  1321, 1440, 420.0),
]

PREVIEW_FRAMES = [84, 260, 456, 648, 852, 1068, 1290, 1410]


# ---------------------------------------------------------------------------
# CLI ARGUMENTS
# ---------------------------------------------------------------------------
def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    parser = argparse.ArgumentParser(description="Generate PIP & Golden Seed 3D Short")
    parser.add_argument("--mode", choices=["preview", "final", "blend_only"], default="preview")
    parser.add_argument("--engine", choices=["auto", "cycles", "eevee"], default="auto")
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--scale", type=int, default=100, help="Resolution percentage (10-100)")
    parser.add_argument("--output_dir", type=str, default=os.path.abspath("./pip_output"))
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--end", type=int, default=TOTAL_FRAMES)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--frames_dir", type=str, default="",
                        help="final mode: write a PNG sequence <dir>/f_####.png instead of an MP4 (render farm)")
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# VERSION-SAFE BLENDER HELPERS (3.6 / 4.x / 5.x)
# ---------------------------------------------------------------------------
def available_engines():
    prop = bpy.types.RenderSettings.bl_rna.properties["engine"]
    engines = [item.identifier for item in prop.enum_items]
    # [FIX 1] Blender 4.3 headless: the static enum omits add-on engines (CYCLES); add registered RenderEngine classes.
    for cls in bpy.types.RenderEngine.__subclasses__():
        ident = getattr(cls, "bl_idname", None)
        if ident and ident not in engines:
            engines.append(ident)
    return engines


def pick_engine(requested):
    engines = available_engines()
    print(f"[INFO] Blender {bpy.app.version_string} | Available engines: {engines}")
    if requested == "cycles" and "CYCLES" in engines:
        return "CYCLES"
    if requested == "eevee":
        for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            if name in engines:
                return name
    # Auto: prefer Cycles if available with GPU, otherwise fast EEVEE
    for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        if name in engines:
            return name
    return "CYCLES" if "CYCLES" in engines else engines[0]


def set_bsdf(bsdf, names, value):
    """Safely assign a Principled BSDF socket across Blender 3.x / 4.x / 5.x."""
    if isinstance(names, str):
        names = [names]
    for name in names:
        sock = bsdf.inputs.get(name)
        if sock is not None:
            sock.default_value = value
            return sock
    return None


def set_smooth(obj):
    if obj.type == "MESH" and obj.data and len(obj.data.polygons) > 0:
        obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
        obj.data.update()


def add_subsurf(obj, levels=2):
    mod = obj.modifiers.new(name="Subsurf", type="SUBSURF")
    mod.levels = min(levels, 2)
    mod.render_levels = levels
    return mod


def add_bevel(obj, width=0.02, segments=2):
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    return mod


def make_collection(name, parent=None):
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def move_to_collection(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def get_fcurves_safe(datablock):
    """Return iterable of fcurves across Blender 3.x/4.x and Blender 5.0+ channelbags."""
    ad = getattr(datablock, "animation_data", None)
    if not ad or not ad.action:
        return []
    action = ad.action
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    try:
        from bpy_extras import anim_utils
        slot = getattr(ad, "action_slot", None)
        if slot is not None:
            cb = anim_utils.action_get_channelbag_for_slot(action, slot)
            if cb and hasattr(cb, "fcurves"):
                return list(cb.fcurves)
    except Exception:
        pass
    return []


def set_key_interpolation(datablock, interp="BEZIER"):
    for fc in get_fcurves_safe(datablock):
        for kp in fc.keyframe_points:
            kp.interpolation = interp


def set_color_management(scene):
    try:
        scene.display_settings.display_device = "sRGB"
    except Exception:
        pass
    for vt in ("AgX", "Filmic", "Standard"):
        try:
            scene.view_settings.view_transform = vt
            break
        except Exception:
            continue
    for look in ("AgX - Medium High Contrast", "Medium High Contrast", "None"):
        try:
            scene.view_settings.look = look
            break
        except Exception:
            continue
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def configure_render(scene, engine_name, samples, scale, mode):
    scene.render.engine = engine_name
    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = scale
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES
    scene.render.use_motion_blur = (mode == "final")
    if scene.render.use_motion_blur:
        scene.render.motion_blur_shutter = 0.35

    set_color_management(scene)

    if engine_name == "CYCLES":
        scene.cycles.samples = samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.025
        # [FIX 2] Some Blender builds (e.g. Debian arm64) ship Cycles without OpenImageDenoise; enabling it aborts the render.
        try:
            import _cycles
            has_oidn = bool(getattr(_cycles, "with_openimagedenoise", True))
        except Exception:
            has_oidn = True
        scene.cycles.use_denoising = has_oidn
        if not has_oidn:
            print("[WARN] This Cycles build has no OpenImageDenoise; rendering without Blender denoising.")
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 3
        scene.cycles.transmission_bounces = 4
        scene.cycles.transparent_max_bounces = 4
        scene.cycles.volume_bounces = 0
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            gpu_enabled = False
            for compute_type in ("OPTIX", "CUDA", "HIP", "METAL"):
                try:
                    prefs.compute_device_type = compute_type
                    prefs.get_devices()
                    devs = [d for d in prefs.devices if d.type == compute_type]
                    if devs:
                        for d in prefs.devices:
                            d.use = (d.type == compute_type)
                        gpu_enabled = True
                        print(f"[INFO] Cycles GPU enabled: {compute_type}")
                        break
                except Exception:
                    continue
            scene.cycles.device = "GPU" if gpu_enabled else "CPU"
        except Exception:
            scene.cycles.device = "CPU"
    else:
        # EEVEE / EEVEE Next
        if hasattr(scene, "eevee"):
            ee = scene.eevee
            if hasattr(ee, "taa_render_samples"):
                ee.taa_render_samples = samples
            if hasattr(ee, "use_gtao"):
                ee.use_gtao = True
            if hasattr(ee, "use_ssr"):
                ee.use_ssr = True
            if hasattr(ee, "use_ssr_refraction"):
                ee.use_ssr_refraction = True
            if hasattr(ee, "use_bloom"):
                ee.use_bloom = True
                ee.bloom_intensity = 0.06
            if hasattr(ee, "use_raytracing"):
                ee.use_raytracing = True
            if hasattr(ee, "use_volumetric_lights"):
                ee.use_volumetric_lights = True
            if hasattr(ee, "shadow_ray_count"):
                ee.shadow_ray_count = 2
            if hasattr(ee, "use_shadow_jitter_viewport"):
                ee.use_shadow_jitter_viewport = True


def configure_video_output(scene, filepath_no_ext):
    """Configure MP4 (H.264) safely on Blender 3.6/4.x/5.x; returns True if native MP4 works."""
    im = scene.render.image_settings
    try:
        # Blender 5.0+ requires media_type = 'VIDEO' before file_format = 'FFMPEG'
        if hasattr(im, "media_type"):
            im.media_type = "VIDEO"
        im.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "HIGH"
        scene.render.ffmpeg.ffmpeg_preset = "GOOD"
        scene.render.filepath = filepath_no_ext + ".mp4"
        return True
    except Exception as exc:
        print(f"[WARN] Native FFmpeg output unavailable ({exc}). Falling back to PNG sequence.")
        if hasattr(im, "media_type"):
            try:
                im.media_type = "IMAGE"
            except Exception:
                pass
        im.file_format = "PNG"
        scene.render.filepath = filepath_no_ext + "_"
        return False


# ---------------------------------------------------------------------------
# PRIMITIVE BUILDERS
# ---------------------------------------------------------------------------
def add_empty(name, col, loc=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    obj.location = loc
    col.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def add_sphere(name, col, radius=1.0, loc=(0, 0, 0), scale=(1, 1, 1), segs=28, rings=18, mat=None, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=rings, radius=radius, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    set_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    move_to_collection(obj, col)
    if parent:
        obj.parent = parent
    return obj


def add_cylinder(name, col, radius=0.5, depth=1.0, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), verts=24, mat=None, parent=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    set_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    move_to_collection(obj, col)
    if parent:
        obj.parent = parent
    return obj


def add_cone(name, col, r1=0.5, r2=0.0, depth=1.0, loc=(0, 0, 0), rot=(0, 0, 0), verts=20, mat=None, parent=None):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    set_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    move_to_collection(obj, col)
    if parent:
        obj.parent = parent
    return obj


def add_box(name, col, size=(1, 1, 1), loc=(0, 0, 0), rot=(0, 0, 0), mat=None, parent=None, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    if bevel > 0.0:
        add_bevel(obj, width=bevel, segments=2)
        set_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    move_to_collection(obj, col)
    if parent:
        obj.parent = parent
    return obj


def add_torus(name, col, major_r=0.5, minor_r=0.1, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), maj_seg=32, min_seg=14, mat=None, parent=None):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=major_r, minor_radius=minor_r,
        major_segments=maj_seg, minor_segments=min_seg,
        location=loc, rotation=rot
    )
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    set_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    move_to_collection(obj, col)
    if parent:
        obj.parent = parent
    return obj


def add_light(name, col, light_type="AREA", loc=(0, 0, 5), rot=(0, 0, 0), color=(1, 1, 1), energy=100.0, size=1.0, spot_size=1.1, spot_blend=0.4, parent=None):
    ldata = bpy.data.lights.new(name=name, type=light_type)
    ldata.color = color
    ldata.energy = energy
    if light_type == "AREA":
        ldata.size = size
    elif light_type == "POINT":
        ldata.shadow_soft_size = size
    elif light_type == "SPOT":
        ldata.shadow_soft_size = size
        ldata.spot_size = spot_size
        ldata.spot_blend = spot_blend
    obj = bpy.data.objects.new(name=name, object_data=ldata)
    obj.location = loc
    obj.rotation_euler = rot
    col.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def aim_object(obj, target_pos):
    direction = Vector(target_pos) - obj.location
    if direction.length < 1e-6:
        return
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def make_camera(name, col, loc, target_obj, lens=42.0, fstop=2.2):
    cdata = bpy.data.cameras.new(name=name)
    cdata.lens = lens
    cdata.clip_start = 0.05
    cdata.clip_end = 250.0
    cdata.dof.use_dof = True
    cdata.dof.focus_object = target_obj
    cdata.dof.aperture_fstop = fstop
    cam = bpy.data.objects.new(name, cdata)
    cam.location = loc
    col.objects.link(cam)
    trk = cam.constraints.new(type="TRACK_TO")
    trk.target = target_obj
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"
    return cam


# ---------------------------------------------------------------------------
# PROCEDURAL PBR MATERIAL LIBRARY
# ---------------------------------------------------------------------------
def build_material(name, base_color=(0.8, 0.8, 0.8, 1.0), metallic=0.0, roughness=0.4,
                   noise_scale=0.0, bump_strength=0.0, rough_var=0.0,
                   emission_color=None, emission_strength=0.0,
                   transmission=0.0, ior=1.45, coat=0.0, sss=0.0, sheen=0.0,
                   use_voronoi=False, color_b=None):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (250, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    set_bsdf(bsdf, "Base Color", base_color)
    set_bsdf(bsdf, "Metallic", metallic)
    set_bsdf(bsdf, "Roughness", roughness)
    set_bsdf(bsdf, "IOR", ior)
    set_bsdf(bsdf, ["Coat Weight", "Clearcoat"], coat)
    set_bsdf(bsdf, ["Subsurface Weight", "Subsurface"], sss)
    set_bsdf(bsdf, ["Sheen Weight", "Sheen"], sheen)
    set_bsdf(bsdf, ["Transmission Weight", "Transmission"], transmission)
    set_bsdf(bsdf, ["Specular IOR Level", "Specular"], 0.55)

    if emission_color is not None and emission_strength > 0.0:
        set_bsdf(bsdf, ["Emission Color", "Emission"], emission_color)
        set_bsdf(bsdf, "Emission Strength", emission_strength)

    if noise_scale > 0.0:
        tex_coord = nodes.new("ShaderNodeTexCoord")
        tex_coord.location = (-750, 0)
        if use_voronoi:
            tex = nodes.new("ShaderNodeTexVoronoi")
            tex.location = (-500, 0)
            tex.inputs["Scale"].default_value = noise_scale
            tex_out = tex.outputs.get("Distance") or tex.outputs[0]
        else:
            tex = nodes.new("ShaderNodeTexNoise")
            tex.location = (-500, 0)
            tex.inputs["Scale"].default_value = noise_scale
            tex.inputs["Detail"].default_value = 6.0
            tex.inputs["Roughness"].default_value = 0.6
            tex_out = tex.outputs["Fac"]
        links.new(tex_coord.outputs["Object"], tex.inputs["Vector"])

        if color_b is not None:
            ramp = nodes.new("ShaderNodeValToRGB")
            ramp.location = (-220, 220)
            ramp.color_ramp.elements[0].position = 0.25
            ramp.color_ramp.elements[0].color = base_color
            ramp.color_ramp.elements[1].position = 0.78
            ramp.color_ramp.elements[1].color = color_b
            links.new(tex_out, ramp.inputs["Fac"])
            links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

        if rough_var > 0.0:
            rmap = nodes.new("ShaderNodeMapRange")
            rmap.location = (-220, -20)
            rmap.inputs["To Min"].default_value = max(0.02, roughness - rough_var)
            rmap.inputs["To Max"].default_value = min(0.98, roughness + rough_var)
            links.new(tex_out, rmap.inputs["Value"])
            links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

        if bump_strength > 0.0:
            bump = nodes.new("ShaderNodeBump")
            bump.location = (-20, -240)
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = 0.03
            links.new(tex_out, bump.inputs["Height"])
            links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def create_materials():
    M = {}
    # PIP Hero Character
    M["ceramic"] = build_material(
        "Ceramic_Cream", (0.94, 0.89, 0.81, 1.0), color_b=(0.82, 0.76, 0.67, 1.0),
        roughness=0.18, rough_var=0.06, noise_scale=9.0, bump_strength=0.04,
        coat=0.65, sss=0.18
    )
    M["brass"] = build_material(
        "Brass_Warm", (0.83, 0.60, 0.24, 1.0), color_b=(0.56, 0.37, 0.14, 1.0),
        metallic=0.92, roughness=0.28, rough_var=0.1, noise_scale=22.0, bump_strength=0.06
    )
    M["visor"] = build_material(
        "Visor_DarkGlass", (0.015, 0.018, 0.028, 1.0), roughness=0.06, coat=1.0
    )
    M["eye_amber"] = build_material(
        "Eye_AmberLED", (1.0, 0.72, 0.18, 1.0), roughness=0.1,
        emission_color=(1.0, 0.68, 0.16, 1.0), emission_strength=14.0
    )
    M["scarf"] = build_material(
        "Scarf_CrimsonWool", (0.68, 0.08, 0.09, 1.0), color_b=(0.42, 0.03, 0.04, 1.0),
        roughness=0.9, noise_scale=55.0, bump_strength=0.35, sheen=0.85, use_voronoi=True
    )
    M["glass_capsule"] = build_material(
        "Capsule_Glass", (0.92, 0.97, 1.0, 1.0), roughness=0.04,
        transmission=0.92, ior=1.48, coat=0.5
    )
    M["seed_gold"] = build_material(
        "Seed_GoldenCore", (1.0, 0.85, 0.28, 1.0), roughness=0.15,
        emission_color=(1.0, 0.78, 0.22, 1.0), emission_strength=18.0
    )

    # Scene 1: Rainy Alley
    M["wet_cobble"] = build_material(
        "Wet_Cobble", (0.07, 0.10, 0.17, 1.0), color_b=(0.14, 0.18, 0.26, 1.0),
        roughness=0.18, rough_var=0.15, noise_scale=6.5, bump_strength=0.38, use_voronoi=True, coat=0.8
    )
    M["brick_dark"] = build_material(
        "Brick_DarkBlue", (0.08, 0.09, 0.14, 1.0), color_b=(0.15, 0.12, 0.16, 1.0),
        roughness=0.72, rough_var=0.15, noise_scale=10.0, bump_strength=0.35
    )
    M["leaf_autumn"] = build_material(
        "Leaf_Autumn", (0.76, 0.28, 0.07, 1.0), color_b=(0.52, 0.12, 0.04, 1.0),
        roughness=0.32, noise_scale=14.0, bump_strength=0.15, sss=0.45, coat=0.45
    )
    M["rain"] = build_material(
        "Rain_Streak", (0.68, 0.84, 1.0, 1.0), roughness=0.05,
        emission_color=(0.60, 0.80, 1.0, 1.0), emission_strength=2.2, transmission=0.6
    )

    # Scene 2: Balcony
    M["wood_warm"] = build_material(
        "Wood_Warm", (0.36, 0.20, 0.10, 1.0), color_b=(0.20, 0.10, 0.05, 1.0),
        roughness=0.58, rough_var=0.14, noise_scale=12.0, bump_strength=0.22
    )
    M["window_warm"] = build_material(
        "Window_WarmGlow", (1.0, 0.72, 0.34, 1.0),
        emission_color=(1.0, 0.68, 0.28, 1.0), emission_strength=9.0
    )
    M["city_silhouette"] = build_material(
        "City_Silhouette", (0.04, 0.06, 0.12, 1.0), roughness=0.65
    )
    M["terracotta"] = build_material(
        "Terracotta", (0.64, 0.28, 0.16, 1.0), color_b=(0.45, 0.18, 0.10, 1.0),
        roughness=0.78, noise_scale=18.0, bump_strength=0.18
    )

    # Scene 3: Lantern Market
    M["lantern_red"] = build_material(
        "Lantern_Red", (0.98, 0.24, 0.14, 1.0), roughness=0.6,
        emission_color=(1.0, 0.25, 0.10, 1.0), emission_strength=8.0, sss=0.5
    )
    M["lantern_gold"] = build_material(
        "Lantern_Gold", (1.0, 0.72, 0.18, 1.0), roughness=0.6,
        emission_color=(1.0, 0.66, 0.14, 1.0), emission_strength=9.0, sss=0.5
    )
    M["lantern_teal"] = build_material(
        "Lantern_Teal", (0.14, 0.85, 0.78, 1.0), roughness=0.6,
        emission_color=(0.12, 0.90, 0.82, 1.0), emission_strength=7.5, sss=0.5
    )
    M["steam"] = build_material(
        "Steam_Soft", (0.96, 0.88, 0.78, 1.0), roughness=0.95,
        emission_color=(1.0, 0.82, 0.62, 1.0), emission_strength=0.9, transmission=0.65
    )

    # Scene 4: Moss Tunnel
    M["stone_moss"] = build_material(
        "Stone_Tunnel", (0.10, 0.14, 0.16, 1.0), color_b=(0.07, 0.22, 0.14, 1.0),
        roughness=0.74, rough_var=0.16, noise_scale=5.5, bump_strength=0.4
    )
    M["moss"] = build_material(
        "Moss_Velvet", (0.10, 0.34, 0.14, 1.0), color_b=(0.20, 0.48, 0.18, 1.0),
        roughness=0.92, noise_scale=28.0, bump_strength=0.45, sheen=0.7
    )
    M["mushroom_cyan"] = build_material(
        "Mushroom_Cyan", (0.16, 0.95, 1.0, 1.0), roughness=0.35,
        emission_color=(0.12, 0.92, 1.0, 1.0), emission_strength=11.0
    )
    M["water_mirror"] = build_material(
        "Water_Mirror", (0.04, 0.12, 0.16, 1.0), roughness=0.03,
        metallic=0.18, coat=1.0, noise_scale=10.0, bump_strength=0.025
    )

    # Scene 5: Bamboo Forest
    M["bamboo"] = build_material(
        "Bamboo_Emerald", (0.11, 0.42, 0.18, 1.0), color_b=(0.22, 0.56, 0.24, 1.0),
        roughness=0.34, noise_scale=16.0, bump_strength=0.12, coat=0.35, sss=0.2
    )
    M["moon"] = build_material(
        "Moon_Silver", (0.94, 0.96, 1.0, 1.0),
        emission_color=(0.88, 0.94, 1.0, 1.0), emission_strength=12.0
    )
    M["firefly"] = build_material(
        "Firefly_Gold", (1.0, 0.88, 0.34, 1.0),
        emission_color=(1.0, 0.84, 0.24, 1.0), emission_strength=18.0
    )

    # Scene 6: Cloud Stairs
    M["stone_pale"] = build_material(
        "Stone_PaleDawn", (0.62, 0.58, 0.66, 1.0), color_b=(0.44, 0.40, 0.50, 1.0),
        roughness=0.72, noise_scale=9.0, bump_strength=0.32
    )
    M["cloud_pink"] = build_material(
        "Cloud_PreDawn", (0.96, 0.78, 0.84, 1.0), color_b=(0.76, 0.66, 0.88, 1.0),
        roughness=0.95, sss=0.8, emission_color=(0.98, 0.72, 0.74, 1.0), emission_strength=0.55
    )
    M["cloud_gold"] = build_material(
        "Cloud_Sunrise", (1.0, 0.90, 0.72, 1.0), color_b=(1.0, 0.74, 0.52, 1.0),
        roughness=0.95, sss=0.8, emission_color=(1.0, 0.82, 0.58, 1.0), emission_strength=0.9
    )

    # Scene 7 & 8: Greenhouse & Sunflower Finale
    M["soil"] = build_material(
        "Soil_Rich", (0.14, 0.09, 0.05, 1.0), color_b=(0.07, 0.04, 0.02, 1.0),
        roughness=0.95, noise_scale=30.0, bump_strength=0.55, use_voronoi=True
    )
    M["sprout"] = build_material(
        "Sprout_Vibrant", (0.18, 0.66, 0.16, 1.0), color_b=(0.34, 0.82, 0.22, 1.0),
        roughness=0.36, sss=0.55, coat=0.25
    )
    M["petal_gold"] = build_material(
        "Sunflower_Petal", (1.0, 0.76, 0.08, 1.0), color_b=(0.98, 0.52, 0.05, 1.0),
        roughness=0.40, sss=0.65, emission_color=(1.0, 0.72, 0.12, 1.0), emission_strength=1.2
    )
    M["sun_core"] = build_material(
        "Sunflower_Core", (0.24, 0.12, 0.04, 1.0), color_b=(0.42, 0.22, 0.06, 1.0),
        roughness=0.85, noise_scale=42.0, bump_strength=0.5, use_voronoi=True
    )
    M["greenhouse_glass"] = build_material(
        "Greenhouse_Glass", (0.94, 0.98, 1.0, 1.0), roughness=0.08,
        transmission=0.88, ior=1.45, emission_color=(1.0, 0.92, 0.74, 1.0), emission_strength=0.12
    )
    M["bird_white"] = build_material(
        "Bird_Origami", (1.0, 0.96, 0.90, 1.0), roughness=0.5,
        emission_color=(1.0, 0.92, 0.78, 1.0), emission_strength=0.6
    )
    return M


# ---------------------------------------------------------------------------
# HERO CHARACTER BUILDER: PIP + RED SCARF + GLOWING SEED CAPSULE
# ---------------------------------------------------------------------------
def build_pip(name_prefix, col, M, loc=(0, 0, 0), rot_z=0.0, hold_capsule=True,
              happy_eyes=False, start_f=1, end_f=168, walk_to=None, wind_dir=0.0, seed_pulse=True):
    root = add_empty(f"{name_prefix}_Root", col, loc=loc)
    root.rotation_euler = (0.0, 0.0, rot_z)

    # Legs + feet (grounded at Z=0)
    for side, sx in (("L", -0.14), ("R", 0.14)):
        add_cylinder(f"{name_prefix}_Leg_{side}", col, 0.065, 0.19, (sx, 0.0, 0.16), mat=M["brass"], parent=root)
        add_sphere(f"{name_prefix}_Foot_{side}", col, 0.09, (sx, 0.03, 0.06), scale=(1.0, 1.35, 0.62), mat=M["ceramic"], parent=root)

    # Torso pivot for cute bob/squash animation
    body_pivot = add_empty(f"{name_prefix}_Body", col, (0, 0, 0.24), parent=root)
    torso = add_sphere(f"{name_prefix}_Torso", col, 0.28, (0, 0, 0.20), scale=(0.95, 0.85, 1.05), mat=M["ceramic"], parent=body_pivot)
    add_subsurf(torso, 1)
    # Brass belly ring + chest emblem
    add_torus(f"{name_prefix}_Waist", col, 0.21, 0.025, (0, 0, 0.08), mat=M["brass"], parent=body_pivot)
    add_cylinder(f"{name_prefix}_Button", col, 0.048, 0.03, (0, 0.23, 0.24), rot=(math.pi / 2, 0, 0), mat=M["brass"], parent=body_pivot)

    # Arms
    arm_pitch = -0.95 if hold_capsule else -0.25
    for side, sx, yaw in (("L", -0.27, 0.25), ("R", 0.27, -0.25)):
        arm = add_cylinder(
            f"{name_prefix}_Arm_{side}", col, 0.055, 0.26,
            (sx, 0.10 if hold_capsule else 0.02, 0.26),
            rot=(arm_pitch, 0.0, yaw), mat=M["ceramic"], parent=body_pivot
        )
        add_sphere(f"{name_prefix}_Joint_{side}", col, 0.062, (sx, 0.0, 0.30), mat=M["brass"], parent=body_pivot)
        hand_y = 0.24 if hold_capsule else 0.06
        hand_z = 0.19 if hold_capsule else 0.16
        add_sphere(f"{name_prefix}_Hand_{side}", col, 0.068, (sx * (0.62 if hold_capsule else 1.05), hand_y, hand_z), mat=M["brass"], parent=body_pivot)

    # Cozy layered crimson wool scarf around neck
    for i, (z_off, mr, mnr, rot_x) in enumerate([
        (0.42, 0.23, 0.062, 0.08),
        (0.47, 0.215, 0.056, -0.06),
    ]):
        add_torus(f"{name_prefix}_ScarfLoop_{i}", col, mr, mnr, (0, 0.01, z_off), rot=(rot_x, 0, 0), mat=M["scarf"], parent=body_pivot)

    # Trailing scarf tails (animated sway!)
    tail_pivot = add_empty(f"{name_prefix}_ScarfTailPivot", col, (0.14, -0.18, 0.42), parent=body_pivot)
    add_box(f"{name_prefix}_ScarfTailA", col, (0.11, 0.04, 0.36), (0.02, -0.05, -0.17), rot=(0.35, wind_dir * 0.6, 0.18), mat=M["scarf"], parent=tail_pivot, bevel=0.018)
    add_box(f"{name_prefix}_ScarfTailB", col, (0.09, 0.035, 0.28), (-0.07, -0.08, -0.13), rot=(0.48, wind_dir * 0.75, -0.14), mat=M["scarf"], parent=tail_pivot, bevel=0.015)

    # Rounded pebble head
    head_pivot = add_empty(f"{name_prefix}_HeadPivot", col, (0, 0, 0.50), parent=body_pivot)
    head = add_sphere(f"{name_prefix}_Head", col, 0.30, (0, 0, 0.23), scale=(1.12, 0.94, 0.96), mat=M["ceramic"], parent=head_pivot)
    add_subsurf(head, 1)

    # Dark glossy visor face screen
    add_sphere(f"{name_prefix}_Visor", col, 0.245, (0, 0.105, 0.22), scale=(1.12, 0.78, 0.72), mat=M["visor"], parent=head_pivot)

    # Expressive Amber LED Eyes
    for side, sx in (("L", -0.105), ("R", 0.105)):
        if happy_eyes:
            add_torus(
                f"{name_prefix}_Eye_{side}", col, 0.052, 0.018,
                (sx, 0.282, 0.23), rot=(math.pi / 2 - 0.15, 0, 0),
                scale=(1.0, 0.75, 1.0), mat=M["eye_amber"], parent=head_pivot
            )
            # Cover bottom half with visor tint look via slight tilt/position
            add_sphere(f"{name_prefix}_EyeCheek_{side}", col, 0.048, (sx, 0.285, 0.195), scale=(1.2, 0.5, 0.7), mat=M["visor"], parent=head_pivot)
        else:
            add_sphere(
                f"{name_prefix}_Eye_{side}", col, 0.052,
                (sx, 0.278, 0.232), scale=(0.95, 0.52, 1.18),
                mat=M["eye_amber"], parent=head_pivot
            )

    # Brass ear dials & tiny antenna
    for side, sx in (("L", -0.325), ("R", 0.325)):
        add_cylinder(f"{name_prefix}_Ear_{side}", col, 0.075, 0.06, (sx, 0, 0.23), rot=(0, math.pi / 2, 0), mat=M["brass"], parent=head_pivot)
    add_cylinder(f"{name_prefix}_AntennaStem", col, 0.016, 0.18, (0, -0.04, 0.56), mat=M["brass"], parent=head_pivot)
    add_sphere(f"{name_prefix}_AntennaTip", col, 0.042, (0, -0.04, 0.66), mat=M["eye_amber"], parent=head_pivot)

    # Hero Prop: Glass Terrarium Acorn Capsule + Glowing Golden Seed
    seed_light = None
    if hold_capsule:
        cap = add_empty(f"{name_prefix}_Capsule", col, (0.0, 0.30, 0.18), parent=body_pivot)
        add_sphere(f"{name_prefix}_CapGlass", col, 0.135, (0, 0, 0.04), scale=(0.92, 0.92, 1.25), mat=M["glass_capsule"], parent=cap)
        add_cylinder(f"{name_prefix}_CapBase", col, 0.105, 0.05, (0, 0, -0.10), mat=M["brass"], parent=cap)
        add_cylinder(f"{name_prefix}_CapTop", col, 0.12, 0.045, (0, 0, 0.175), mat=M["brass"], parent=cap)
        add_torus(f"{name_prefix}_CapRim", col, 0.118, 0.016, (0, 0, 0.155), mat=M["brass"], parent=cap)
        seed_obj = add_sphere(f"{name_prefix}_Seed", col, 0.058, (0, 0, 0.04), scale=(0.82, 0.82, 1.25), mat=M["seed_gold"], parent=cap)
        seed_light = add_light(f"{name_prefix}_SeedGlow", col, "POINT", (0.0, 0.06, 0.08), color=(1.0, 0.78, 0.28), energy=14.0, size=0.18, parent=cap)
        if seed_pulse:
            for f in range(start_f, end_f + 1, 24):
                s = 1.15 if ((f - start_f) // 24) % 2 == 0 else 0.92
                seed_obj.scale = (0.82 * s, 0.82 * s, 1.25 * s)
                seed_obj.keyframe_insert("scale", frame=f)
                seed_light.data.energy = 18.0 if s > 1.0 else 10.5
                seed_light.data.keyframe_insert("energy", frame=f)

    # Charming living animation (walk/bob, head curiosity tilt, scarf flutter)
    if walk_to is not None:
        root.location = loc
        root.keyframe_insert("location", frame=start_f)
        root.location = walk_to
        root.keyframe_insert("location", frame=end_f)
        set_key_interpolation(root, "BEZIER")

    step = 18
    for idx, f in enumerate(range(start_f, end_f + 1, step)):
        bob = 0.038 if idx % 2 == 0 else 0.0
        body_pivot.location = (0, 0, 0.24 + bob)
        body_pivot.keyframe_insert("location", frame=f)

        tilt_x = math.radians(4.0 if idx % 2 == 0 else -2.0)
        tilt_y = math.radians(5.0 if idx % 4 == 0 else -4.0)
        head_pivot.rotation_euler = (tilt_x, tilt_y, 0.0)
        head_pivot.keyframe_insert("rotation_euler", frame=f)

        sway = math.radians(14.0 + 10.0 * math.sin(idx * 0.9)) + wind_dir * 0.45
        tail_pivot.rotation_euler = (sway, 0.0, math.radians(6.0 * math.cos(idx * 0.7)))
        tail_pivot.keyframe_insert("rotation_euler", frame=f)

    set_key_interpolation(body_pivot, "BEZIER")
    set_key_interpolation(head_pivot, "BEZIER")
    set_key_interpolation(tail_pivot, "BEZIER")
    return root, seed_light


# ---------------------------------------------------------------------------
# SCENE BUILDERS (ALL 8 DISTINCT VERTICAL ENVIRONMENTS)
# ---------------------------------------------------------------------------
def build_scene_1_rainy_alley(M, scene, rng):
    _, name, sf, ef, ox = SCENES[0]
    col = make_collection(name)

    # Wet cobbled ground & alley walls
    add_box("S1_Floor", col, (8.0, 18.0, 0.4), (ox, 2.0, -0.2), mat=M["wet_cobble"])
    add_box("S1_WallL", col, (1.2, 18.0, 10.0), (ox - 2.6, 2.0, 4.8), mat=M["brick_dark"])
    add_box("S1_WallR", col, (1.2, 18.0, 10.0), (ox + 2.6, 2.0, 4.8), mat=M["brick_dark"])
    add_box("S1_BackWall", col, (8.0, 1.0, 12.0), (ox, 9.0, 5.8), mat=M["brick_dark"])

    # Warm arched window far up in the vertical frame
    add_box("S1_WindowGlow", col, (1.1, 0.2, 1.8), (ox + 0.65, 8.45, 4.4), mat=M["window_warm"])
    add_box("S1_WinFrameH", col, (1.2, 0.26, 0.08), (ox + 0.65, 8.42, 4.4), mat=M["brick_dark"])
    add_box("S1_WinFrameV", col, (0.08, 0.26, 1.85), (ox + 0.65, 8.42, 4.4), mat=M["brick_dark"])

    # Drainpipe & puddles
    add_cylinder("S1_Pipe", col, 0.09, 9.0, (ox - 1.9, 1.6, 4.4), mat=M["brass"])
    add_cylinder("S1_Puddle", col, 1.4, 0.012, (ox, -0.9, 0.006), scale=(1.0, 1.35, 1.0), mat=M["water_mirror"])

    # Oversized fallen autumn leaf sheltering PIP
    leaf = add_sphere("S1_AutumnLeaf", col, 0.95, (ox - 0.12, 0.12, 1.38), scale=(1.15, 0.85, 0.08), mat=M["leaf_autumn"])
    leaf.rotation_euler = (0.18, -0.22, 0.35)
    add_cylinder("S1_LeafStem", col, 0.025, 0.65, (ox - 0.78, 0.32, 1.65), rot=(0.2, -0.9, 0.3), mat=M["wood_warm"])

    # PIP
    build_pip("S1_PIP", col, M, loc=(ox, 0.1, 0.0), rot_z=math.radians(172), hold_capsule=True, start_f=sf, end_f=ef)

    # Animated rain streaks falling dynamically
    for i in range(52):
        rx = ox + rng.uniform(-2.1, 2.1)
        ry = rng.uniform(-1.6, 5.8)
        rz_start = rng.uniform(2.6, 7.6)
        streak = add_cylinder(f"S1_Rain_{i}", col, 0.009, rng.uniform(0.32, 0.62), (rx, ry, rz_start), rot=(0.06, 0.14, 0), mat=M["rain"])
        speed = rng.uniform(3.8, 6.2)
        t_cycle = max(18, int(24 * 6.0 / speed))
        for f in (sf, min(ef, sf + t_cycle), ef):
            drop = ((f - sf) / t_cycle) * 5.8
            streak.location = (rx - drop * 0.08, ry, rz_start - (drop % 5.8))
            streak.keyframe_insert("location", frame=f)

    # Cool blue moonlight & warm bounce lighting
    add_light("S1_MoonKey", col, "AREA", (ox - 1.5, 4.5, 6.8), rot=(0.55, 0.25, 0.1), color=(0.38, 0.58, 1.0), energy=360.0, size=3.2)
    add_light("S1_Rim", col, "SPOT", (ox + 1.8, 5.8, 4.6), rot=(0.95, 0.0, 2.7), color=(0.55, 0.78, 1.0), energy=500.0, size=0.8)
    add_light("S1_WindowFill", col, "POINT", (ox + 0.6, 7.2, 4.2), color=(1.0, 0.68, 0.28), energy=220.0, size=1.0)

    # Vertical tilt-up camera
    tgt = add_empty("S1_Target", col, (ox, 0.1, 0.35))
    tgt.location = (ox, -0.4, 0.18)
    tgt.keyframe_insert("location", frame=sf)
    tgt.location = (ox, 0.1, 0.68)
    tgt.keyframe_insert("location", frame=ef)
    set_key_interpolation(tgt, "BEZIER")

    cam = make_camera("S1_Cam", col, (ox + 0.32, -2.55, 0.58), tgt, lens=38.0, fstop=2.0)
    cam.location = (ox + 0.32, -2.75, 0.42)
    cam.keyframe_insert("location", frame=sf)
    cam.location = (ox - 0.18, -2.15, 0.92)
    cam.keyframe_insert("location", frame=ef)
    set_key_interpolation(cam, "BEZIER")
    m = scene.timeline_markers.new(name=name, frame=sf)
    m.camera = cam


def build_scene_2_balcony(M, scene, rng):
    _, name, sf, ef, ox = SCENES[1]
    col = make_collection(name)

    # Slatted wooden balcony deck
    for i in range(9):
        add_box(f"S2_Plank_{i}", col, (6.0, 0.34, 0.12), (ox, -1.2 + i * 0.38, -0.06), mat=M["wood_warm"], bevel=0.015)

    # Back wall & glowing workshop arched window
    add_box("S2_Wall", col, (8.0, 0.5, 9.0), (ox, 1.8, 4.2), mat=M["brick_dark"])
    add_box("S2_WinBack", col, (2.2, 0.12, 3.0), (ox - 0.3, 1.50, 2.2), mat=M["window_warm"])
    add_box("S2_WinM1", col, (2.3, 0.18, 0.10), (ox - 0.3, 1.46, 2.2), mat=M["wood_warm"])
    add_box("S2_WinM2", col, (0.10, 0.18, 3.1), (ox - 0.3, 1.46, 2.2), mat=M["wood_warm"])

    # Balcony railing & copper pipe
    add_box("S2_RailTop", col, (6.2, 0.16, 0.12), (ox, -1.25, 1.15), mat=M["wood_warm"], bevel=0.02)
    # [STAGING FIX S2] posts moved out of the camera's sight-line sweep (x ~ -0.75..+0.65 at the rail plane);
    # originally 7 posts at ox-2.4 + i*0.8, the centre one cut straight through PIP.
    for i, px in enumerate((-2.65, -1.85, -1.05, 1.05, 1.85, 2.65)):
        add_cylinder(f"S2_RailPost_{i}", col, 0.04, 1.18, (ox + px, -1.25, 0.58), mat=M["brass"])

    # Cozy shelves, glowing glass jars, terracotta pot
    add_box("S2_Shelf", col, (1.8, 0.45, 0.09), (ox + 1.35, 1.25, 1.6), mat=M["wood_warm"])
    for i, c in enumerate((M["lantern_gold"], M["lantern_teal"], M["seed_gold"])):
        add_cylinder(f"S2_Jar_{i}", col, 0.11, 0.28 + 0.06 * i, (ox + 0.85 + i * 0.42, 1.25, 1.78 + 0.03 * i), mat=c)
    add_cone("S2_Pot", col, 0.24, 0.34, 0.46, (ox - 1.45, 0.85, 0.23), mat=M["terracotta"])
    for i in range(6):
        ang = i * (math.pi / 3.0)
        add_sphere(f"S2_Fern_{i}", col, 0.28, (ox - 1.45 + 0.22 * math.cos(ang), 0.85 + 0.22 * math.sin(ang), 0.62), scale=(1.5, 0.5, 0.25), mat=M["sprout"])

    # Distant city towers with sparkling warm bokeh lights
    for i in range(12):
        tx = ox + rng.uniform(-7.0, 7.0)
        ty = rng.uniform(12.0, 26.0)
        th = rng.uniform(6.0, 18.0)
        add_box(f"S2_Tower_{i}", col, (rng.uniform(1.6, 3.2), 1.6, th), (tx, ty, th * 0.3 - 5.0), mat=M["city_silhouette"])
        for j in range(5):
            add_box(f"S2_CityDot_{i}_{j}", col, (0.28, 0.1, 0.28), (tx + rng.uniform(-0.6, 0.6), ty - 0.85, rng.uniform(-1.0, th * 0.6 - 2.0)), mat=M["window_warm"])

    # Diagonal hanging clothesline string overhead
    add_cylinder("S2_Rope", col, 0.02, 7.0, (ox + 0.2, -0.6, 2.3), rot=(0.0, 1.38, 0.05), mat=M["brass"])

    # PIP happily stepping across balcony
    build_pip(
        "S2_PIP", col, M,
        loc=(ox - 0.65, 0.25, 0.0), rot_z=math.radians(150),
        hold_capsule=True, start_f=sf, end_f=ef,
        walk_to=(ox + 0.55, 0.12, 0.0)
    )

    add_light("S2_WarmKey", col, "AREA", (ox - 0.4, 1.1, 2.5), rot=(1.35, 0.0, 0.0), color=(1.0, 0.68, 0.32), energy=420.0, size=2.4)
    add_light("S2_MoonFill", col, "AREA", (ox + 2.5, -2.5, 4.5), rot=(0.75, 0.0, 0.6), color=(0.45, 0.65, 1.0), energy=140.0, size=3.0)

    tgt = add_empty("S2_Target", col, (ox, 0.18, 0.62))
    tgt.location = (ox - 0.55, 0.2, 0.55)
    tgt.keyframe_insert("location", frame=sf)
    tgt.location = (ox + 0.45, 0.15, 0.65)
    tgt.keyframe_insert("location", frame=ef)
    set_key_interpolation(tgt, "BEZIER")

    cam = make_camera("S2_Cam", col, (ox - 0.9, -2.85, 1.05), tgt, lens=40.0, fstop=2.2)
    cam.location = (ox - 0.95, -2.85, 1.05)
    cam.keyframe_insert("location", frame=sf)
    cam.location = (ox + 0.85, -2.55, 0.95)
    cam.keyframe_insert("location", frame=ef)
    set_key_interpolation(cam, "BEZIER")
    m = scene.timeline_markers.new(name=name, frame=sf)
    m.camera = cam


def build_scene_3_lantern_market(M, scene, rng):
    _, name, sf, ef, ox = SCENES[2]
    col = make_collection(name)

    add_box("S3_Floor", col, (7.0, 22.0, 0.4), (ox, 4.0, -0.2), mat=M["wet_cobble"])
    for side in (-1, 1):
        add_box(f"S3_Facade_{side}", col, (1.2, 22.0, 11.0), (ox + side * 2.55, 4.0, 5.2), mat=M["wood_warm"])
        # Wooden awning eaves
        for k in range(3):
            add_box(f"S3_Eave_{side}_{k}", col, (1.1, 20.0, 0.14), (ox + side * 1.9, 4.0, 2.2 + k * 2.2), rot=(0, side * 0.25, 0), mat=M["brick_dark"])

    # Wooden market crates
    for i in range(6):
        cx = ox + (-1.45 if i % 2 == 0 else 1.45)
        cy = 0.6 + i * 1.65
        add_box(f"S3_Crate_{i}", col, (0.68, 0.68, 0.62), (cx, cy, 0.31), rot=(0, 0, rng.uniform(-0.2, 0.2)), mat=M["wood_warm"], bevel=0.025)

    # Vertical rows of glowing Red, Gold, and Teal paper lanterns
    lantern_mats = [M["lantern_red"], M["lantern_gold"], M["lantern_teal"]]
    for row in range(6):
        ly = 0.2 + row * 1.75
        for side in (-1, 1):
            for tier in range(3):
                lz = 1.95 + tier * 1.45 + rng.uniform(-0.18, 0.18)
                lx = ox + side * (1.22 + rng.uniform(-0.28, 0.22))
                lmat = lantern_mats[(row + tier + (0 if side < 0 else 1)) % 3]
                lan = add_sphere(f"S3_Lantern_{row}_{side}_{tier}", col, 0.24, (lx, ly, lz), scale=(1.0, 1.0, 1.28), mat=lmat)
                add_cylinder(f"S3_LanCap_{row}_{side}_{tier}", col, 0.11, 0.05, (lx, ly, lz + 0.30), mat=M["brass"])
                for f in (sf, (sf + ef) // 2, ef):
                    sw = 0.06 * math.sin((row * 1.3 + tier) + (f - sf) * 0.04)
                    lan.location = (lx + sw, ly, lz)
                    lan.keyframe_insert("location", frame=f)

    # Soft glowing rising steam puffs
    for i in range(8):
        sx = ox + rng.uniform(-1.3, 1.3)
        sy = rng.uniform(1.0, 6.5)
        st = add_sphere(f"S3_Steam_{i}", col, rng.uniform(0.28, 0.48), (sx, sy, 0.6), mat=M["steam"])
        st.location = (sx, sy, 0.5)
        st.keyframe_insert("location", frame=sf)
        st.location = (sx + 0.2, sy, 3.8 + rng.uniform(0.0, 1.6))
        st.keyframe_insert("location", frame=ef)

    # PIP darting joyfully through market lane
    build_pip(
        "S3_PIP", col, M,
        loc=(ox - 0.15, 2.2, 0.0), rot_z=math.radians(180),
        hold_capsule=True, happy_eyes=False, start_f=sf, end_f=ef,
        walk_to=(ox + 0.12, -0.35, 0.0)
    )

    add_light("S3_WarmTop", col, "AREA", (ox, 2.0, 5.8), rot=(0.2, 0, 0), color=(1.0, 0.58, 0.24), energy=360.0, size=3.8)
    add_light("S3_RedBounce", col, "POINT", (ox - 1.3, 1.8, 2.6), color=(1.0, 0.25, 0.16), energy=220.0, size=0.9)
    add_light("S3_TealAccent", col, "POINT", (ox + 1.4, 3.2, 3.4), color=(0.18, 0.92, 0.88), energy=260.0, size=0.9)

    tgt = add_empty("S3_Target", col, (ox, 0.8, 0.68))
    tgt.location = (ox - 0.1, 2.0, 0.62)
    tgt.keyframe_insert("location", frame=sf)
    tgt.location = (ox + 0.1, -0.25, 0.68)
    tgt.keyframe_insert("location", frame=ef)
    set_key_interpolation(tgt, "BEZIER")

    cam = make_camera("S3_Cam", col, (ox + 0.22, -2.55, 0.85), tgt, lens=35.0, fstop=2.2)
    cam.location = (ox + 0.28, -2.2, 0.72)
    cam.keyframe_insert("location", frame=sf)
    cam.location = (ox - 0.22, -3.1, 1.15)
    cam.keyframe_insert("location", frame=ef)
    set_key_interpolation(cam, "BEZIER")
    m = scene.timeline_markers.new(name=name, frame=sf)
    m.camera = cam


def build_scene_4_moss_tunnel(M, scene, rng):
    _, name, sf, ef, ox = SCENES[3]
    col = make_collection(name)

    # Mirror-like shallow cavern water floor
    add_box("S4_Water", col, (8.0, 24.0, 0.2), (ox, 5.0, -0.1), mat=M["water_mirror"])

    # Cathedral-like vaulted stone arches receding into depth
    for i in range(7):
        ay = -1.0 + i * 2.4
        add_torus(f"S4_Arch_{i}", col, 3.1, 0.42, (ox, ay, 0.8), rot=(math.pi / 2, 0, 0), scale=(0.95, 1.38, 1.0), mat=M["stone_moss"])
        # Side moss ledges
        for side in (-1, 1):
            add_sphere(f"S4_MossLedge_{i}_{side}", col, 0.9, (ox + side * 2.3, ay, 0.18), scale=(1.2, 1.4, 0.45), mat=M["moss"])

    # Back wall silhouette
    add_box("S4_Back", col, (10.0, 0.8, 12.0), (ox, 16.0, 5.0), mat=M["stone_moss"])

    # Stepping stones crossing the shallow mirror water
    stone_coords = [
        (ox - 0.2, -0.9), (ox + 0.15, -0.15), (ox - 0.12, 0.65),
        (ox + 0.08, 1.45), (ox - 0.18, 2.3), (ox + 0.12, 3.2),
    ]
    for i, (sx, sy) in enumerate(stone_coords):
        add_cylinder(f"S4_StepStone_{i}", col, 0.44, 0.18, (sx, sy, 0.04), scale=(1.0, 0.85, 1.0), mat=M["stone_moss"])

    # Glowing cyan bioluminescent mushroom clusters
    for i in range(18):
        side = -1 if i % 2 == 0 else 1
        mx = ox + side * rng.uniform(1.45, 2.35)
        my = rng.uniform(-0.4, 8.5)
        h = rng.uniform(0.28, 0.72)
        add_cylinder(f"S4_MushStem_{i}", col, 0.045, h, (mx, my, h * 0.5 + 0.12), mat=M["stone_pale"])
        add_sphere(f"S4_MushCap_{i}", col, rng.uniform(0.14, 0.28), (mx, my, h + 0.14), scale=(1.2, 1.2, 0.52), mat=M["mushroom_cyan"])

    # Floating glowing cyan spores
    for i in range(36):
        px = ox + rng.uniform(-2.0, 2.0)
        py = rng.uniform(-1.0, 7.5)
        pz = rng.uniform(0.4, 4.8)
        sp = add_sphere(f"S4_Spore_{i}", col, rng.uniform(0.02, 0.042), (px, py, pz), mat=M["mushroom_cyan"])
        sp.location = (px, py, pz)
        sp.keyframe_insert("location", frame=sf)
        sp.location = (px + rng.uniform(-0.35, 0.35), py, pz + rng.uniform(0.45, 1.2))
        sp.keyframe_insert("location", frame=ef)

    # PIP crossing the glowing water stones
    build_pip(
        "S4_PIP", col, M,
        loc=(ox + 0.08, 1.45, 0.13), rot_z=math.radians(175),
        hold_capsule=True, start_f=sf, end_f=ef,
        walk_to=(ox - 0.12, 0.65, 0.13)
    )

    add_light("S4_MoonShaft", col, "SPOT", (ox, 1.8, 6.2), rot=(0.28, 0.0, 0.0), color=(0.42, 0.88, 1.0), energy=680.0, size=1.1, spot_size=0.9)
    add_light("S4_CyanL", col, "POINT", (ox - 1.8, 2.4, 1.2), color=(0.12, 0.94, 1.0), energy=180.0, size=0.6)
    add_light("S4_CyanR", col, "POINT", (ox + 1.8, 3.6, 1.4), color=(0.10, 0.88, 0.96), energy=180.0, size=0.6)

    tgt = add_empty("S4_Target", col, (ox, 1.1, 0.82))
    cam = make_camera("S4_Cam", col, (ox + 0.35, -2.5, 0.85), tgt, lens=36.0, fstop=2.4)
    cam.location = (ox + 0.35, -2.6, 0.72)
    cam.keyframe_insert("location", frame=sf)
    cam.location = (ox - 0.28, -2.1, 1.25)
    cam.keyframe_insert("location", frame=ef)
    set_key_interpolation(cam, "BEZIER")
    m = scene.timeline_markers.new(name=name, frame=sf)
    m.camera = cam


def build_scene_5_bamboo_forest(M, scene, rng):
    _, name, sf, ef, ox = SCENES[4]
    col = make_collection(name)

    # Misty ground & curved mossy log bridge
    add_box("S5_Ground", col, (16.0, 24.0, 0.4), (ox, 5.0, -0.8), mat=M["moss"])
    add_cylinder("S5_LogBridge", col, 0.48, 7.2, (ox, 0.35, -0.30), rot=(0.0, math.pi / 2, 0.08), mat=M["wood_warm"])
    add_box("S5_MossStrip", col, (6.5, 0.52, 0.14), (ox, 0.35, 0.16), rot=(0, 0, 0.08), mat=M["moss"], bevel=0.05)

    # Huge glowing silver moon high in the vertical frame
    add_sphere("S5_Moon", col, 2.6, (ox + 0.4, 15.5, 6.2), mat=M["moon"])

    # Towering emerald bamboo forest
    for i in range(46):
        bx = ox + rng.uniform(-5.8, 5.8)
        by = rng.uniform(1.6, 12.8)
        if abs(bx - ox) < 1.15 and by < 3.4:
            continue
        r = rng.uniform(0.11, 0.22)
        h = rng.uniform(9.0, 15.0)
        lean = rng.uniform(-0.07, 0.07)
        add_cylinder(f"S5_Bamboo_{i}", col, r, h, (bx, by, h * 0.44 - 0.8), rot=(lean * 0.4, lean, 0), mat=M["bamboo"])
        # Bamboo ring nodes
        for node_z in (1.2, 2.8, 4.4, 6.0):
            add_torus(f"S5_BNode_{i}_{node_z}", col, r * 1.04, 0.025, (bx, by, node_z), mat=M["sprout"])

    # Golden fireflies swirling playfully around PIP & seed
    for i in range(42):
        angle = rng.uniform(0.0, math.tau)
        rad = rng.uniform(0.55, 3.0)
        fx = ox + math.cos(angle) * rad
        fy = 0.4 + math.sin(angle) * rad * 0.8
        fz = rng.uniform(0.5, 4.4)
        ff = add_sphere(f"S5_Firefly_{i}", col, rng.uniform(0.026, 0.052), (fx, fy, fz), mat=M["firefly"])
        for step_idx, f in enumerate((sf, (sf + ef) // 2, ef)):
            a2 = angle + step_idx * 0.85
            ff.location = (ox + math.cos(a2) * rad, 0.4 + math.sin(a2) * rad * 0.8, fz + 0.35 * math.sin(step_idx + i))
            ff.keyframe_insert("location", frame=f)

    # Happy PIP smiling across mossy bridge!
    build_pip(
        "S5_PIP", col, M,
        loc=(ox - 0.72, 0.35, 0.22), rot_z=math.radians(135),
        hold_capsule=True, happy_eyes=True, start_f=sf, end_f=ef,
        walk_to=(ox + 0.52, 0.35, 0.22)
    )

    add_light("S5_MoonBack", col, "AREA", (ox + 0.5, 9.5, 6.5), rot=(1.1, 0, 0), color=(0.56, 0.78, 1.0), energy=480.0, size=4.5)
    add_light("S5_EmeraldFill", col, "AREA", (ox - 2.4, -1.8, 3.2), rot=(0.8, 0, -0.6), color=(0.24, 0.78, 0.48), energy=150.0, size=3.0)

    tgt = add_empty("S5_Target", col, (ox, 0.35, 1.0))
    cam = make_camera("S5_Cam", col, (ox + 0.15, -3.1, 1.05), tgt, lens=35.0, fstop=2.2)
    cam.location = (ox - 0.45, -3.2, 0.92)
    cam.keyframe_insert("location", frame=sf)
    cam.location = (ox + 0.42, -2.75, 1.38)
    cam.keyframe_insert("location", frame=ef)
    set_key_interpolation(cam, "BEZIER")
    m = scene.timeline_markers.new(name=name, frame=sf)
    m.camera = cam


def build_scene_6_cloud_stairs(M, scene, rng):
    _, name, sf, ef, ox = SCENES[5]
    col = make_collection(name)

    # Central ancient stone spire
    add_cylinder("S6_Pillar", col, 1.15, 14.0, (ox, 0.8, 1.0), mat=M["stone_pale"])

    # Spiraling ancient stone steps climbing toward dawn
    num_steps = 20
    top_pos = None
    for i in range(num_steps):
        # [STAGING FIX S6] spiral rotated by pi (was -1.6 + i*0.24) so steps 11..16, where PIP climbs,
        # sit on the camera side of the pillar instead of behind it.
        ang = -1.6 + math.pi + i * 0.24
        sz = -1.4 + i * 0.28
        sx = ox + math.cos(ang) * 1.95
        sy = 0.8 + math.sin(ang) * 1.95
        add_box(f"S6_Step_{i}", col, (1.25, 0.72, 0.24), (sx, sy, sz), rot=(0, 0, ang), mat=M["stone_pale"], bevel=0.03)
        if i == 11:
            pip_start = (sx, sy, sz + 0.12)
        if i == 16:
            top_pos = (sx, sy, sz + 0.12)

    # Billowing purple-pink-peach pre-dawn cloud sea
    for i in range(28):
        ang = rng.uniform(0.0, math.tau)
        rad = rng.uniform(2.6, 8.8)
        cx = ox + math.cos(ang) * rad
        cy = 1.2 + math.sin(ang) * rad
        cz = rng.uniform(-2.6, 1.4)
        cmat = M["cloud_pink"] if cz < 0.0 else M["cloud_gold"]
        add_sphere(f"S6_Cloud_{i}", col, rng.uniform(1.1, 2.5), (cx, cy, cz), scale=(1.55, 1.25, 0.65), mat=cmat)

    # PIP climbing heroically with wind-swept scarf
    build_pip(
        "S6_PIP", col, M,
        loc=pip_start, rot_z=math.radians(175),
        hold_capsule=True, start_f=sf, end_f=ef,
        walk_to=top_pos, wind_dir=1.0
    )

    add_light("S6_DawnKey", col, "AREA", (ox + 3.8, 3.2, 6.4), rot=(0.95, 0.35, 1.2), color=(1.0, 0.68, 0.44), energy=620.0, size=3.8)
    add_light("S6_TwilightRim", col, "AREA", (ox - 3.6, -1.8, 5.2), rot=(0.75, -0.35, -0.7), color=(0.56, 0.48, 0.96), energy=260.0, size=3.2)

    tgt = add_empty("S6_Target", col, (ox, 0.8, 2.2))
    tgt.location = (pip_start[0], pip_start[1], pip_start[2] + 0.55)
    tgt.keyframe_insert("location", frame=sf)
    tgt.location = (top_pos[0], top_pos[1], top_pos[2] + 0.62)
    tgt.keyframe_insert("location", frame=ef)
    set_key_interpolation(tgt, "BEZIER")

    cam = make_camera("S6_Cam", col, (ox + 0.2, -4.6, 2.6), tgt, lens=38.0, fstop=2.8)
    # [STAGING FIX S6] start pulled in/up (was -0.8, -3.4, +0.45): with the rotated spiral that spot sat inside S6_Cloud_15.
    cam.location = (pip_start[0] - 0.6, pip_start[1] - 2.9, pip_start[2] + 0.8)
    cam.keyframe_insert("location", frame=sf)
    cam.location = (top_pos[0] + 1.1, top_pos[1] - 3.2, top_pos[2] + 1.35)
    cam.keyframe_insert("location", frame=ef)
    set_key_interpolation(cam, "BEZIER")
    m = scene.timeline_markers.new(name=name, frame=sf)
    m.camera = cam


def build_scene_7_greenhouse(M, scene, rng):
    _, name, sf, ef, ox = SCENES[6]
    col = make_collection(name)

    # Warm rooftop stone floor
    add_box("S7_Floor", col, (10.0, 12.0, 0.35), (ox, 1.0, -0.175), mat=M["stone_pale"])

    # Glass-domed greenhouse arches (brass ribs + glass panels)
    for i in range(4):
        ang = i * (math.pi / 4.0)
        add_torus(f"S7_DomeRib_{i}", col, 4.1, 0.08, (ox, 1.0, 1.8), rot=(math.pi / 2, 0, ang), mat=M["brass"])
    add_torus("S7_DomeBase", col, 4.1, 0.12, (ox, 1.0, 1.8), mat=M["brass"])
    add_sphere("S7_DomeGlass", col, 4.06, (ox, 1.0, 1.8), scale=(1.0, 1.0, 0.95), mat=M["greenhouse_glass"])

    # Hero terracotta planter filled with rich soil
    add_cone("S7_Pot", col, 0.56, 0.72, 0.86, (ox, 0.35, 0.43), mat=M["terracotta"])
    add_torus("S7_PotRim", col, 0.72, 0.08, (ox, 0.35, 0.85), mat=M["terracotta"])
    add_sphere("S7_Soil", col, 0.65, (ox, 0.35, 0.78), scale=(1.0, 1.0, 0.28), mat=M["soil"])

    # Magic sprouting seed & growing vibrant stem + leaves
    sprout_root = add_empty("S7_SproutRoot", col, (ox, 0.35, 0.86))
    add_cylinder("S7_Stem", col, 0.045, 1.05, (0, 0, 0.52), mat=M["sprout"], parent=sprout_root)
    add_sphere("S7_LeafL", col, 0.32, (-0.28, 0.04, 0.62), scale=(1.4, 0.62, 0.18), mat=M["sprout"], parent=sprout_root)
    add_sphere("S7_LeafR", col, 0.34, (0.28, -0.04, 0.78), scale=(1.45, 0.64, 0.18), mat=M["sprout"], parent=sprout_root)
    add_sphere("S7_Bud", col, 0.14, (0, 0, 1.08), mat=M["seed_gold"], parent=sprout_root)

    sprout_root.scale = (0.001, 0.001, 0.001)
    sprout_root.keyframe_insert("scale", frame=sf)
    sprout_root.scale = (0.001, 0.001, 0.001)
    sprout_root.keyframe_insert("scale", frame=sf + 36)
    sprout_root.scale = (1.15, 1.15, 1.15)
    sprout_root.keyframe_insert("scale", frame=ef - 18)
    sprout_root.scale = (1.0, 1.0, 1.0)
    sprout_root.keyframe_insert("scale", frame=ef)
    set_key_interpolation(sprout_root, "BEZIER")

    # Shimmering golden magic motes rising from soil
    for i in range(28):
        ang = rng.uniform(0, math.tau)
        rad = rng.uniform(0.1, 0.85)
        mx = ox + math.cos(ang) * rad
        my = 0.35 + math.sin(ang) * rad
        mote = add_sphere(f"S7_Mote_{i}", col, rng.uniform(0.02, 0.045), (mx, my, 0.9), mat=M["firefly"])
        mote.location = (mx, my, 0.88)
        mote.keyframe_insert("location", frame=sf + 28)
        mote.location = (mx + rng.uniform(-0.25, 0.25), my, rng.uniform(1.8, 3.3))
        mote.keyframe_insert("location", frame=ef)

    # Joyful PIP standing beside the planter watching it bloom!
    build_pip(
        "S7_PIP", col, M,
        loc=(ox - 1.08, 0.22, 0.0), rot_z=math.radians(-115),
        hold_capsule=False, happy_eyes=True, start_f=sf, end_f=ef
    )

    add_light("S7_GoldenSun", col, "AREA", (ox + 2.8, 2.8, 4.8), rot=(0.85, 0.25, 0.9), color=(1.0, 0.80, 0.44), energy=750.0, size=3.4)
    add_light("S7_MagicBloom", col, "POINT", (ox, 0.35, 1.25), color=(1.0, 0.82, 0.28), energy=120.0, size=0.45)

    # [STAGING FIX S7] was target (ox-0.35, 0.32, 0.95), 40 mm, cam (ox-0.25,-2.4,1.15)->(ox-0.45,-3.1,1.38):
    # the pot filled the frame and PIP sat half outside the left edge. Aim between PIP and the planter,
    # widen to 30 mm, and keep the camera inside the glass dome.
    tgt = add_empty("S7_Target", col, (ox - 0.52, 0.28, 0.80))
    cam = make_camera("S7_Cam", col, (ox - 0.55, -2.6, 1.2), tgt, lens=30.0, fstop=2.2)
    cam.location = (ox - 0.45, -2.35, 1.12)
    cam.keyframe_insert("location", frame=sf)
    cam.location = (ox - 0.65, -2.8, 1.32)
    cam.keyframe_insert("location", frame=ef)
    set_key_interpolation(cam, "BEZIER")
    m = scene.timeline_markers.new(name=name, frame=sf)
    m.camera = cam


def build_scene_8_sunrise_finale(M, scene, rng):
    _, name, sf, ef, ox = SCENES[7]
    col = make_collection(name)

    # Rooftop sanctuary ledge
    add_box("S8_Rooftop", col, (8.0, 6.0, 0.4), (ox, 0.0, -0.2), mat=M["stone_pale"])
    add_cone("S8_Pot", col, 0.56, 0.72, 0.86, (ox, 0.2, 0.43), mat=M["terracotta"])
    add_torus("S8_PotRim", col, 0.72, 0.08, (ox, 0.2, 0.85), mat=M["terracotta"])
    add_sphere("S8_Soil", col, 0.65, (ox, 0.2, 0.78), scale=(1.0, 1.0, 0.28), mat=M["soil"])

    # Giant luminous golden sunflower towering proudly into the sky!
    sf_root = add_empty("S8_FlowerRoot", col, (ox, 0.2, 0.85))
    add_cylinder("S8_Stem", col, 0.09, 2.85, (0, 0, 1.42), mat=M["sprout"], parent=sf_root)
    add_sphere("S8_LeafL", col, 0.56, (-0.52, 0.06, 1.2), scale=(1.45, 0.65, 0.16), mat=M["sprout"], parent=sf_root)
    add_sphere("S8_LeafR", col, 0.58, (0.54, -0.06, 1.55), scale=(1.48, 0.68, 0.16), mat=M["sprout"], parent=sf_root)

    head = add_empty("S8_FlowerHead", col, (0, -0.08, 2.95), parent=sf_root)
    head.rotation_euler = (math.radians(-10), 0.0, 0.0)
    add_sphere("S8_Core", col, 0.48, (0, 0, 0), scale=(1.0, 0.42, 1.0), mat=M["sun_core"], parent=head)
    num_petals = 20
    for i in range(num_petals):
        ang = i * (math.tau / num_petals)
        px = math.cos(ang) * 0.76
        pz = math.sin(ang) * 0.76
        pet = add_sphere(f"S8_Petal_{i}", col, 0.26, (px, -0.02, pz), scale=(1.85, 0.22, 0.62), mat=M["petal_gold"], parent=head)
        pet.rotation_euler = (0.0, -ang, 0.0)

    # Gentle sunrise bloom pulse on flower head
    head.scale = (0.88, 0.88, 0.88)
    head.keyframe_insert("scale", frame=sf)
    head.scale = (1.06, 1.06, 1.06)
    head.keyframe_insert("scale", frame=ef)
    set_key_interpolation(head, "BEZIER")

    # Fluffy golden sunrise clouds below & around horizon
    for i in range(26):
        cx = ox + rng.uniform(-9.5, 9.5)
        cy = rng.uniform(3.2, 18.0)
        cz = rng.uniform(-1.8, 3.8)
        add_sphere(f"S8_Cloud_{i}", col, rng.uniform(1.4, 3.2), (cx, cy, cz), scale=(1.65, 1.15, 0.58), mat=M["cloud_gold"])

    # Stylized tiny glowing origami birds gliding across sunrise
    for i in range(9):
        bx = ox - 3.6 + i * 0.65
        by = rng.uniform(4.2, 9.0)
        bz = rng.uniform(2.8, 5.2)
        bird = add_empty(f"S8_Bird_{i}", col, (bx, by, bz))
        add_box(f"S8_BirdWingL_{i}", col, (0.34, 0.14, 0.02), (-0.15, 0, 0), rot=(0, -0.35, 0.2), mat=M["bird_white"], parent=bird)
        add_box(f"S8_BirdWingR_{i}", col, (0.34, 0.14, 0.02), (0.15, 0, 0), rot=(0, 0.35, -0.2), mat=M["bird_white"], parent=bird)
        bird.location = (bx, by, bz)
        bird.keyframe_insert("location", frame=sf)
        bird.location = (bx + 2.8, by + 1.2, bz + 0.9)
        bird.keyframe_insert("location", frame=ef)

    # PIP sitting proudly & happily on the terracotta pot rim!
    build_pip(
        "S8_PIP", col, M,
        loc=(ox - 0.52, -0.26, 0.72), rot_z=math.radians(155),
        hold_capsule=False, happy_eyes=True, start_f=sf, end_f=ef, wind_dir=0.6
    )

    add_light("S8_SunriseKey", col, "AREA", (ox + 3.2, 5.2, 6.2), rot=(1.05, 0.25, 0.6), color=(1.0, 0.78, 0.36), energy=920.0, size=5.0)
    add_light("S8_FlowerGlow", col, "POINT", (ox, -0.2, 3.6), color=(1.0, 0.80, 0.28), energy=260.0, size=1.0)
    add_light("S8_SkyFill", col, "AREA", (ox - 2.8, -3.5, 4.0), rot=(0.8, 0, -0.45), color=(1.0, 0.88, 0.72), energy=240.0, size=4.2)

    tgt = add_empty("S8_Target", col, (ox, 0.2, 2.25))
    cam = make_camera("S8_Cam", col, (ox, -4.2, 2.2), tgt, lens=36.0, fstop=2.8)
    cam.location = (ox - 0.2, -3.6, 1.85)
    cam.keyframe_insert("location", frame=sf)
    cam.location = (ox + 0.35, -7.8, 3.25)
    cam.keyframe_insert("location", frame=ef)
    set_key_interpolation(cam, "BEZIER")
    m = scene.timeline_markers.new(name=name, frame=sf)
    m.camera = cam


# ---------------------------------------------------------------------------
# ANIMATED WORLD BACKGROUND PER SCENE (EXACT MOOD PROGRESSION)
# ---------------------------------------------------------------------------
def setup_world_moods(scene):
    world = bpy.data.worlds.new("PIP_MasterWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (400, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (100, 0)
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # (start_frame, end_frame, RGB color, strength)
    moods = [
        (1,    168,  (0.018, 0.036, 0.095, 1.0), 0.75),  # Rainy Cobalt Night
        (169,  360,  (0.035, 0.052, 0.125, 1.0), 0.85),  # Cozy Night Balcony
        (361,  552,  (0.065, 0.025, 0.035, 1.0), 0.65),  # Lantern Night Market
        (553,  744,  (0.010, 0.048, 0.065, 1.0), 0.55),  # Bioluminescent Tunnel
        (745,  960,  (0.022, 0.072, 0.085, 1.0), 0.90),  # Misty Bamboo Moonlight
        (961,  1176, (0.180, 0.115, 0.245, 1.0), 1.15),  # Lavender Pre-Dawn Clouds
        (1177, 1320, (0.580, 0.360, 0.200, 1.0), 1.25),  # Golden Hour Greenhouse
        (1321, 1440, (0.980, 0.620, 0.280, 1.0), 1.45),  # Radiant Sunrise Finale
    ]
    for sf, ef, col_rgba, strength in moods:
        bg.inputs["Color"].default_value = col_rgba
        bg.inputs["Color"].keyframe_insert("default_value", frame=sf)
        bg.inputs["Color"].keyframe_insert("default_value", frame=ef)
        bg.inputs["Strength"].default_value = strength
        bg.inputs["Strength"].keyframe_insert("default_value", frame=sf)
        bg.inputs["Strength"].keyframe_insert("default_value", frame=ef)

    set_key_interpolation(nt, "CONSTANT")


# ---------------------------------------------------------------------------
# MAIN ENTRYPOINT
# ---------------------------------------------------------------------------
def main():
    args = parse_args()
    os.makedirs(args.output_dir, exist_ok=True)
    rng = random.Random(args.seed)

    # Start clean
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    engine_name = pick_engine(args.engine)
    configure_render(scene, engine_name, args.samples, args.scale, args.mode)
    setup_world_moods(scene)

    print("[INFO] Creating procedural PBR materials...")
    M = create_materials()

    print("[INFO] Building 8 distinct vertical 3D scenes...")
    build_scene_1_rainy_alley(M, scene, rng)
    build_scene_2_balcony(M, scene, rng)
    build_scene_3_lantern_market(M, scene, rng)
    build_scene_4_moss_tunnel(M, scene, rng)
    build_scene_5_bamboo_forest(M, scene, rng)
    build_scene_6_cloud_stairs(M, scene, rng)
    build_scene_7_greenhouse(M, scene, rng)
    build_scene_8_sunrise_finale(M, scene, rng)

    # Set initial active camera
    first_cam = bpy.data.objects.get("S1_Cam")
    if first_cam:
        scene.camera = first_cam

    blend_path = os.path.join(args.output_dir, "pip_golden_seed.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"[INFO] Saved Blender project: {blend_path}")

    if args.mode == "blend_only":
        print("[DONE] blend_only mode complete.")
        return

    if args.mode == "preview":
        scene.render.image_settings.file_format = "PNG"
        preview_dir = os.path.join(args.output_dir, "previews")
        os.makedirs(preview_dir, exist_ok=True)
        for idx, pf in enumerate(PREVIEW_FRAMES):
            scene.frame_set(pf)
            out_png = os.path.join(preview_dir, f"scene_{idx + 1}_f{pf:04d}.png")
            scene.render.filepath = out_png
            print(f"[PREVIEW] Rendering Scene {idx + 1} (frame {pf}) -> {out_png}")
            bpy.ops.render.render(write_still=True)
        print(f"[DONE] All 8 preview frames saved to: {preview_dir}")
        return

    # Final animation render
    scene.frame_start = max(1, args.start)
    scene.frame_end = min(TOTAL_FRAMES, args.end)
    base_out = os.path.join(args.output_dir, "pip_golden_seed_vertical")
    if args.frames_dir:
        # [FARM] PNG frames, numbered by absolute frame; the farm encodes the chunk.
        os.makedirs(args.frames_dir, exist_ok=True)
        im = scene.render.image_settings
        if hasattr(im, "media_type"):
            im.media_type = "IMAGE"
        im.file_format = "PNG"
        im.color_mode = "RGB"
        im.compression = 15
        scene.render.filepath = os.path.join(args.frames_dir, "f_")
        is_mp4 = False
    else:
        is_mp4 = configure_video_output(scene, base_out)
    print(f"[FINAL] Rendering frames {scene.frame_start}..{scene.frame_end} using {engine_name} ({WIDTH}x{HEIGHT} @ {args.scale}%)...")
    bpy.ops.render.render(animation=True)

    if is_mp4:
        print(f"[DONE] Final MP4 rendered: {base_out}.mp4")
    else:
        print(f"[DONE] PNG sequence saved with prefix: {base_out}_")
        print(f"Stitch with FFmpeg: ffmpeg -framerate {FPS} -i {base_out}_%04d.png -c:v libx264 -pix_fmt yuv420p -crf 18 {base_out}.mp4")


if __name__ == "__main__":
    main()