import soundfile as sf, numpy as np, json
from kokoro_onnx import Kokoro
k = Kokoro("kokoro-v1.0.onnx", "voices-v1.0.bin")
voice = "am_michael"; speed = 1.15
# (section, display text, spoken text or None)
L = [
 (1, "No engine. No gears to shift. No exhaust. So how does an electric car move?", None),
 (1, "Let's look inside.", None),
 (2, "It starts with the battery pack: hundreds of cells, grouped into modules, in the floor.", None),
 (2, "Together they store energy at around 400 volts DC.", "Together they store energy at around four hundred volts, D C."),
 (3, "The motor needs AC, so the inverter switches the DC into three-phase alternating current.", "The motor needs A C, so the inverter switches the D C into three-phase alternating current."),
 (3, "Its frequency sets the motor's speed.", None),
 (4, "In the motor, the stator coils create a rotating magnetic field that pulls the rotor around, with instant torque.", None),
 (5, "A single-speed reduction gear multiplies that torque and drives the axle and the wheels.", None),
 (6, "Lift off, and the motor becomes a generator. Regenerative braking sends energy back to the battery.", None),
 (7, "At home, AC power goes through the onboard charger, which converts it to DC.", "At home, A C power goes through the onboard charger, which converts it to D C."),
 (7, "A DC fast charger bypasses it, and feeds the battery directly.", "A D C fast charger bypasses it, and feeds the battery directly."),
 (8, "Battery, inverter, motor, gear. That's how an electric car works.", None),
]
out = []
for i, (s, disp, sp) in enumerate(L):
    a, sr = k.create(sp or disp, voice=voice, speed=speed, lang="en-us")
    idx = np.where(np.abs(a) > 0.01)[0]; a = a[max(0, idx[0] - 240):idx[-1] + 1200]
    sf.write(f"l{i:02d}.wav", a, sr)
    out.append(dict(i=i, sec=s, text=disp, dur=round(len(a) / sr, 3)))
    print(i, s, round(len(a) / sr, 2), flush=True)
print("total", sum(o['dur'] for o in out))
json.dump(dict(voice=voice, speed=speed, sr=sr, lines=out), open("vo.json", "w"), indent=1)
