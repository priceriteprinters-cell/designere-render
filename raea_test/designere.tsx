// Designere by Sajid Ahmed: a 5 s vertical brand sting (1080x1920, 30 fps, 150 frames), drawn from shapes only.
import { AbsoluteFill, Composition, Easing, interpolate, random, registerRoot, staticFile, useCurrentFrame } from "raea";

const W = 1080, H = 1920, FPS = 30, DUR = 150;
const GOLD = "#D9B45A", GOLD_LIGHT = "#F6E1A1", GOLD_DEEP = "#9C7428";
const OUT = Easing.out(Easing.cubic);
const INOUT = Easing.inOut(Easing.cubic);
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const ease = (f: number, a: number, b: number, from: number, to: number, e = OUT) =>
  interpolate(f, [a, b], [from, to], { ...clamp, easing: e });

const FONTS = `@font-face { font-family: "Playfair Display"; src: url("${staticFile("fonts/playfair.ttf")}"); font-weight: 400 900; }
@font-face { font-family: "Inter"; src: url("${staticFile("fonts/inter-latin-600-normal.woff2")}"); font-weight: 600; }`;

const MARK = 440;          // the mark's box, px
const MARK_CY = 640;       // the mark's centre, px from the top
const TITLE_TOP = 930;     // "Designere"
const SUB_TOP = 1150;      // "by Sajid Ahmed" (everything ends above y = 1280, the bottom third)

function Particles({ f }: { f: number }) {
  const dots = [];
  for (let i = 0; i < 70; i++) {
    const x = random("px" + i) * W;
    const y0 = 200 + random("py" + i) * 1500;
    const speed = 30 + random("ps" + i) * 110;
    const size = 2 + random("pr" + i) * 4;
    const phase = random("ph" + i) * Math.PI * 2;
    const y = y0 - (f / DUR) * speed;
    const tw = 0.45 + 0.55 * Math.sin(phase + f * 0.12);
    const o = ease(f, 0, 30, 0, 1) * tw * (0.25 + 0.5 * random("po" + i));
    dots.push(<circle key={i} cx={x} cy={y} r={size / 2} fill={GOLD_LIGHT} opacity={o} />);
  }
  return <svg style={{ position: "absolute", left: 0, top: 0 }} width={W} height={H}>{dots}</svg>;
}

function Sweeps({ f }: { f: number }) {
  // two hairlines cross the frame through the mark's centre in opposite directions, then a third under the title
  const a = ease(f, 0, 26, -W, W, INOUT);
  const b = ease(f, 6, 32, W, -W, INOUT);
  const o = ease(f, 26, 40, 1, 0, INOUT);
  return (
    <svg style={{ position: "absolute", left: 0, top: 0 }} width={W} height={H}>
      <defs>
        <linearGradient id="hair" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor={GOLD} stopOpacity="0" />
          <stop offset="0.5" stopColor={GOLD_LIGHT} stopOpacity="1" />
          <stop offset="1" stopColor={GOLD} stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect x={a} y={MARK_CY - 252} width={W} height={2} fill="url(#hair)" opacity={o} />
      <rect x={b} y={MARK_CY + 252} width={W} height={2} fill="url(#hair)" opacity={o} />
    </svg>
  );
}

function Mark({ f }: { f: number }) {
  const ringLen = 2 * Math.PI * 190;
  const ring = ease(f, 4, 42, 0, 1, INOUT);
  const dLen = 80 * 2 + 200 + Math.PI * 100; // stem, two flats, the bowl
  const dDraw = ease(f, 12, 50, 0, 1, Easing.inOut(Easing.quad));
  const dFill = ease(f, 46, 64, 0, 0.16);
  const tri = ease(f, 40, 60, 0, 1);
  const triScale = 0.6 + 0.4 * tri + 0.06 * Math.sin(Math.min(1, ease(f, 40, 66, 0, 1)) * Math.PI);
  const glow = ease(f, 30, 70, 0, 1) * (0.85 + 0.15 * Math.sin(f * 0.08));
  const scale = ease(f, 0, 70, 0.9, 1);
  const shine = ease(f, 96, 130, -420, 560, INOUT);
  return (
    <div style={{ position: "absolute", left: (W - MARK) / 2, top: MARK_CY - MARK / 2, width: MARK, height: MARK, transform: `scale(${scale})`, opacity: 1 }}>
      <svg width={MARK} height={MARK} viewBox="0 0 400 400">
        <defs>
          <radialGradient id="glow" cx="0.5" cy="0.5" r="0.5">
            <stop offset="0" stopColor={GOLD} stopOpacity="0.38" />
            <stop offset="0.55" stopColor={GOLD_DEEP} stopOpacity="0.12" />
            <stop offset="1" stopColor="#000000" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor={GOLD_LIGHT} />
            <stop offset="0.5" stopColor={GOLD} />
            <stop offset="1" stopColor={GOLD_DEEP} />
          </linearGradient>
          <linearGradient id="shine" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stopColor="#FFFFFF" stopOpacity="0" />
            <stop offset="0.5" stopColor="#FFF6D8" stopOpacity="0.55" />
            <stop offset="1" stopColor="#FFFFFF" stopOpacity="0" />
          </linearGradient>
          <clipPath id="inner"><circle cx="200" cy="200" r="186" /></clipPath>
        </defs>
        <circle cx="200" cy="200" r="200" fill="url(#glow)" opacity={glow} />
        <circle cx="200" cy="200" r="190" fill="none" stroke="url(#gold)" strokeWidth="4"
          strokeDasharray={`${ringLen * ring} ${ringLen}`} transform="rotate(-90 200 200)" strokeLinecap="round" />
        <path d="M120 100 L200 100 A100 100 0 0 1 200 300 L120 300 Z" fill={GOLD} fillOpacity={dFill}
          stroke="url(#gold)" strokeWidth="14" strokeLinejoin="round" strokeLinecap="round"
          strokeDasharray={`${dLen * dDraw} ${dLen}`} />
        <g transform={`translate(196 200) scale(${triScale}) translate(-196 -200)`} opacity={tri}>
          <path d="M160 150 L160 250 L245 200 Z" fill="url(#gold)" strokeLinejoin="round" />
        </g>
        <g clipPath="url(#inner)">
          <rect x={shine} y="-60" width="90" height="520" fill="url(#shine)" transform="rotate(20 200 200)" />
        </g>
      </svg>
    </div>
  );
}

function Title({ f }: { f: number }) {
  const word = "Designere";
  const letters = word.split("").map((ch, i) => {
    const s = 50 + i * 3;
    const y = ease(f, s, s + 18, 46, 0);
    const o = ease(f, s, s + 14, 0, 1);
    return <span key={i} style={{ display: "inline-block", transform: `translateY(${y}px)`, opacity: o }}>{ch}</span>;
  });
  const track = ease(f, 50, 110, 10, 2);
  return (
    <div style={{ position: "absolute", left: 60, right: 60, top: TITLE_TOP, textAlign: "center", fontFamily: "Playfair Display",
      fontWeight: 600, fontSize: 148, lineHeight: 1.1, letterSpacing: track, color: GOLD_LIGHT,
      textShadow: "0 0 28px rgba(217,180,90,0.35)", opacity: 1, transform: "scale(1)" }}>{letters}</div>
  );
}

function Sub({ f }: { f: number }) {
  const rule = ease(f, 76, 102, 0, 1, INOUT);
  const o = ease(f, 86, 110, 0, 1);
  const y = ease(f, 86, 110, 18, 0);
  const track = ease(f, 86, 130, 22, 10);
  return (
    <>
      <div style={{ position: "absolute", left: W / 2 - 230 * rule, width: 460 * rule, top: SUB_TOP - 26, height: 2,
        background: GOLD, opacity: 0.9 }} />
      <div style={{ position: "absolute", left: 60, right: 60, top: SUB_TOP, textAlign: "center", fontFamily: "Inter",
        fontWeight: 600, fontSize: 54, letterSpacing: track, color: GOLD, opacity: o, transform: `translateY(${y}px)` }}>
        BY SAJID AHMED
      </div>
    </>
  );
}

function Sting() {
  const f = useCurrentFrame();
  const push = interpolate(f, [0, DUR - 1], [1, 1.035], clamp);
  const vig = ease(f, 0, 40, 0, 1);
  return (
    <AbsoluteFill style={{ background: "#000000" }}>
      <style>{FONTS}</style>
      <svg style={{ position: "absolute", left: 0, top: 0, opacity: vig }} width={W} height={H}>
        <defs>
          <radialGradient id="bg" cx="0.5" cy="0.36" r="0.75">
            <stop offset="0" stopColor="#2A2110" stopOpacity="1" />
            <stop offset="0.45" stopColor="#0C0905" stopOpacity="1" />
            <stop offset="1" stopColor="#000000" stopOpacity="1" />
          </radialGradient>
        </defs>
        <rect x="0" y="0" width={W} height={H} fill="url(#bg)" />
      </svg>
      <Particles f={f} />
      <div style={{ position: "absolute", left: 0, top: 0, width: W, height: H, transform: `scale(${push})`, opacity: 1 }}>
        <Sweeps f={f} />
        <Mark f={f} />
        <Title f={f} />
        <Sub f={f} />
      </div>
    </AbsoluteFill>
  );
}

registerRoot(() => <Composition id="designere" component={Sting} width={W} height={H} fps={FPS} durationInFrames={DUR} />);
