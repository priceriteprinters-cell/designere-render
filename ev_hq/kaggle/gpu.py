import bpy, sys
p = bpy.context.preferences.addons['cycles'].preferences
for t in ('OPTIX','CUDA'):
    try:
        p.compute_device_type = t; p.get_devices(); break
    except Exception: pass
for d in p.devices: d.use = (d.type != 'CPU')
print('devices', [(d.name, d.type, d.use) for d in p.devices])
s = bpy.context.scene
s.cycles.device = 'GPU'
s.render.filepath = '/kaggle/working/frames/f_'
