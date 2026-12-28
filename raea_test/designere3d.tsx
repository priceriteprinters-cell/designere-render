// Designere by Sajid Ahmed: a 5 s cinematic 3D logo sting (1080x1920, 30 fps, 150 frames), Bevy 0.20 through raea/3d.
// A thick beveled gold D with a play-triangle cut through it turns in out of the dark over a black glossy floor, lit by
// a CC0 studio HDRI (Poly Haven "Studio Small 03", studio_small_03_2k.hdr) plus a key spot and two rim lights; the
// word "Designere" (Playfair Display 600, extruded + rounded bevel, built offline by make_assets.py) rises in below
// it; a light sweeps across both at the end. Gold dust drifts through the depth of field. 2D: "BY SAJID AHMED".
import { AbsoluteFill, Composition, Easing, interpolate, random, registerRoot, staticFile, useCurrentFrame } from "raea";
import { Bloom, DepthOfField, Environment, Fog, Grade, Model, Sphere, ToneMapping } from "raea/3d";
import { StandardMaterial } from "raea/pbr";
import { Cuboid, Mesh3d } from "raea/mesh";
import { AmbientLight, PointLight, SpotLight } from "raea/light";
import { Transform } from "raea/transform";
import { Camera3d } from "raea/camera";
import { LinearRgba, Srgba } from "raea/color";

const W = 1080, H = 1920, FPS = 30, DUR = 150;
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const ease = (f: number, a: number, b: number, from: number, to: number, e = Easing.out(Easing.cubic)) =>
  interpolate(f, [a, b], [from, to], { ...clamp, easing: e });
const INOUT = Easing.inOut(Easing.cubic);

// gold: linear F0 of gold is about (1.0, 0.77, 0.34); a touch deeper and warmer for richness
const GOLD = "#F2C762";
const FLOOR_Y = -0.78;
const D_Y = 0.8;
const WORD_S = 0.37;          // the word's em in metres
const WORD_Y = -0.25 - 0.294 * WORD_S; // centre of the word's cap height at y -0.25
// the floor's picture: black glass, a faint warm pool under the logo, more opaque (less reflection) away from it
const FLOOR_TEX = "data:image/svg+xml;utf8," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024"><defs><radialGradient id="g" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#1a130b" stop-opacity="0.80"/><stop offset="0.035" stop-color="#0d0a07" stop-opacity="0.86"/><stop offset="0.09" stop-color="#030303" stop-opacity="0.95"/><stop offset="1" stop-color="#000000" stop-opacity="1"/></radialGradient></defs><rect width="1024" height="1024" fill="url(#g)"/></svg>`);
const FONTS = `@font-face { font-family: "Inter"; src: url("${staticFile("fonts/inter-latin-600-normal.woff2")}"); font-weight: 600; }`;

function mixHex(a: string, b: string, t: number) {
  const p = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const A = p(a), B = p(b);
  return "#" + A.map((v, i) => Math.round(v + (B[i] - v) * t).toString(16).padStart(2, "0")).join("");
}

function Gold({ rough = 0.16 }: { rough?: number }) {
  return <StandardMaterial base_color={GOLD} metallic={1} perceptual_roughness={rough} reflectance={0.5} />;
}

function Dust({ f }: { f: number }) {
  const parts = [];
  for (let i = 0; i < 40; i++) {
    const x = (random("dx" + i) - 0.5) * 4.2;
    const z = -2.8 + random("dz" + i) * 5.0;          // some far behind (bokeh), some close to the lens
    const y0 = -0.9 + random("dy" + i) * 3.4;
    const rise = (0.08 + random("ds" + i) * 0.22) * (f / FPS);
    const sway = Math.sin(f * 0.035 + random("dp" + i) * 6.28) * 0.05;
    const r = 0.0035 + random("dr" + i) * 0.0065;
    const tw = 0.55 + 0.45 * Math.sin(f * (0.08 + random("dt" + i) * 0.1) + random("dq" + i) * 6.28);
    const glow = ease(f, 0, 25, 0.35, 1) * tw * (4 + 8 * random("dg" + i));
    parts.push(
      <Mesh3d key={i} name={"dust" + i} transform={Transform.fromXyz(x + sway, y0 + rise, z)}>
        <Sphere radius={r} />
        <StandardMaterial base_color="#000000" unlit={false} emissive={LinearRgba.from(Srgba.hex("#FFD58A")).mul(glow)} />
      </Mesh3d>,
    );
  }
  return <>{parts}</>;
}

// each letter's centre along the word, in ems (letters.json from make_assets.py)
const LETTER_X = [-2.0632, -1.3883, -0.88, -0.4674, -0.0074, 0.6091, 1.1867, 1.7026, 2.2047];

function Word({ f }: { f: number }) {
  const out = [];
  for (let i = 0; i < LETTER_X.length; i++) {
    const s0 = 42 + i * 3;
    const sc = WORD_S * ease(f, s0, s0 + 9, 0.001, 1, Easing.out(Easing.quad));
    const rx = ease(f, s0, s0 + 26, -1.5, 0, Easing.out(Easing.back(1.6)));
    const y = WORD_Y - ease(f, s0, s0 + 20, 0.12, 0);
    const x = LETTER_X[i] * WORD_S;
    out.push(
      <Model key={"l" + i} name={"letter" + i} src={staticFile(`letter_${i}.glb`)} position={[x, y, 0.15]} rotation={[rx, 0, 0]} scale={sc} floating>
        <StandardMaterial base_color={GOLD} metallic={1} perceptual_roughness={0.15} />
      </Model>,
      <Model key={"m" + i} name={"letter" + i + "-r"} src={staticFile(`letter_${i}_m.glb`)} position={[x, 2 * FLOOR_Y - y, 0.15]} rotation={[-rx, 0, 0]} scale={sc} floating allowOverlap>
        <StandardMaterial base_color={GOLD} metallic={1} perceptual_roughness={0.15} />
      </Model>,
    );
  }
  return <>{out}</>;
}

function Sting() {
  const f = useCurrentFrame();
  // camera: a slow push in with a gentle orbit from the right, settling (one continuous ease, no reverse)
  const t = ease(f, 0, DUR - 1, 0, 1, Easing.out(Easing.quad));
  const ang = interpolate(t, [0, 1], [0.42, 0.08]);
  const dist = interpolate(t, [0, 1], [7.4, 6.15]);
  const camY = interpolate(t, [0, 1], [0.95, 0.55]);
  const cam = Transform.fromXyz(Math.sin(ang) * dist, camY, Math.cos(ang) * dist).lookingAt([0, 0.02, 0]);
  const focus = Math.hypot(Math.sin(ang) * dist, camY - 0.1, Math.cos(ang) * dist - 0.12); // on the word; the mark is 0.15 m behind

  // the D: turns in from three-quarter, rises a little and settles (impact at ~frame 56)
  const dTurn = ease(f, 0, 56, -1.25, 0, Easing.out(Easing.back(1.15)));
  const dRise = ease(f, 0, 56, -0.22, 0, Easing.out(Easing.cubic));
  const dY = D_Y + dRise;
  const idle = Math.sin(f * 0.045) * 0.035 * ease(f, 56, 90, 0, 1);

  // lights
  const envI = ease(f, 0, 50, 0.55, 1.0) * ease(f, 118, 149, 1, 0.78) + 0.35 * Math.exp(-Math.pow((f - 57) / 5, 2)); // a lift at impact
  const envRot = interpolate(f, [0, DUR - 1], [-0.9, 0.5]) + ease(f, 104, 138, 0, 0.6, INOUT);
  const sweepX = ease(f, 102, 136, -3.2, 3.2, INOUT);
  const sweepOn = Math.sin(Math.PI * Math.min(1, Math.max(0, (f - 102) / 34)));
  const bloom = 0.16 + 0.12 * Math.exp(-Math.pow((f - 57) / 6, 2)) + 0.08 * sweepOn;

  const sub = ease(f, 74, 100, 0, 1);
  const subTrack = interpolate(sub, [0, 1], [0.6, 0.36]);
  return (
    <AbsoluteFill style={{ background: "#000000" }}>
      <style>{FONTS}</style>
      <Camera3d transform={cam} projection={{ Perspective: { fov: (42 * Math.PI) / 180 } }}>
        <DepthOfField focal_distance={focus} aperture_f_stops={1.1} max_circle_of_confusion_diameter={36} mode="Gaussian" />
      </Camera3d>
      <ToneMapping mode="tony" exposure={0.1} />
      <Bloom intensity={bloom} threshold={0.95} />
      <Grade temperature={0.06} vignette={{ intensity: 0.55, radius: 0.85, smoothness: 0.6 }} />
      <Fog color="#000000" near={6.5} far={16} />
      <Environment src={staticFile("studio_small_03_2k.hdr")} intensity={envI} rotation={envRot} />
      <AmbientLight brightness={0} />
      {/* key: a soft warm spot high front-left */}
      <SpotLight transform={Transform.fromXyz(-2.6, 3.4, 3.6).lookingAt([0, 0.5, 0])} intensity={2600000} color="#FFF1DC"
        outer_angle={0.55} inner_angle={0.2} />
      {/* rims behind: warm right, cooler left, to edge the bevels */}
      <PointLight transform={Transform.fromXyz(2.3, 2.2, -2.2)} intensity={1800000} color="#FFDCA6" range={12} />
      <PointLight transform={Transform.fromXyz(-2.4, 0.6, -2.0)} intensity={900000} color="#CFE0FF" range={12} />
      {/* the end sweep: a bright light crossing close in front */}
      <PointLight transform={Transform.fromXyz(sweepX, 1.0, 2.3)} intensity={sweepOn * 1500000} color="#FFF3D6" range={8} />

      {/* the mark and its reflection */}
      <Model name="mark" src={staticFile("d_mark.glb")} position={[0, dY + idle, 0]} rotation={[0, dTurn + idle * 0.6, 0]} floating>
        <StandardMaterial material="Bevel" base_color={GOLD} metallic={1} perceptual_roughness={0.07} />
        <StandardMaterial material="Face" base_color={GOLD} metallic={1} perceptual_roughness={0.26} />
      </Model>
      <Model name="mark-r" src={staticFile("d_mark_mirror.glb")} position={[0, 2 * FLOOR_Y - (dY + idle), 0]} rotation={[0, dTurn + idle * 0.6, 0]} floating allowOverlap>
        <StandardMaterial material="Bevel" base_color={GOLD} metallic={1} perceptual_roughness={0.07} />
        <StandardMaterial material="Face" base_color={GOLD} metallic={1} perceptual_roughness={0.26} />
      </Model>
      {/* the word, letter by letter, hinging up from its baseline, and its reflection */}
      <Word f={f} />
      {/* black glass floor: semi-opaque so the mirrored copies read as a dimmed reflection */}
      <Mesh3d name="floor" transform={Transform.fromXyz(0, FLOOR_Y - 0.005, 0)}>
        <Cuboid half_size={[30, 0.005, 30]} />
        <StandardMaterial base_color="#ffffff" base_color_texture={FLOOR_TEX} alpha_mode="Blend" unlit />
      </Mesh3d>
      <Dust f={f} />

      <div data-allow-overlap style={{ position: "absolute", left: 0, width: W, top: 1168, textAlign: "center", opacity: sub,
        fontFamily: "Inter", fontWeight: 600, fontSize: 50, letterSpacing: `${subTrack}em`, color: "#E9CE8E",
        textShadow: "0 0 18px rgba(255,200,110,0.35)", paddingLeft: `${subTrack}em` }}>
        BY SAJID AHMED
      </div>
    </AbsoluteFill>
  );
}

registerRoot(() => <Composition id="designere3d" component={Sting} width={W} height={H} fps={FPS} durationInFrames={DUR} />);
