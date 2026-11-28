// KAIZEN CLIPS LIVING ENVIRONMENTS: what keeps a Blender still plate from looking like a backdrop. Everything is a
// pure function of time T (s), drawn per frame over or under the plate layers written by tools/kz-set.py:
//
//   <Sky>          the sky behind a plate rendered with the "sky" layer (alpha where the sky is): set.json colours,
//                  sun glow and painted cumulus banks drifting at three depths (cover 0 = clear .. 1 = overcast/storm)
//   <Wind>         veg.png (plants only, from the "wind" layer) over back.png (the set with plants hidden from the
//                  camera but still casting shadows), warped by a travelling noise field: gusts roll through trees,
//                  grass, bushes and laundry. Pure displacement, so nothing doubles or smears.
//   <FgPlants>     tall grass / reeds / weeds right in front of the lens, swaying, out of focus: frames the shot and
//                  gives the strongest parallax (the Ahuizotl reeds, generalised for every genre)
//   <ChimneySmoke> smoke from every chimney in view (set.json marks.chimneys), drifting with the wind
//   <Critters>     chickens (and later more animals) wandering and pecking at world positions
//   <Walkers>      background villagers crossing the set at their own pace
//
// All of it is seeded, so every render worker draws the same frame and cached segments stay valid.
import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { CamJ, V2, V3, project } from "./camera";
import { ContactShadow, Smoke } from "./fx";
import { Actor, CAST_LIGHT } from "./Actor";
import type { Look } from "../characters/rig";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const hash = (i: number, k = 1) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };
type RGB = [number, number, number];
const toS = (c: number) => Math.round(255 * clamp01(c) ** (1 / 2.2));
const css = (c: RGB, k = 1) => `rgb(${toS(c[0] * k)},${toS(c[1] * k)},${toS(c[2] * k)})`;
const lerp3 = (a: RGB, b: RGB, k: number): RGB => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];

export type SkyJ = { zenith: RGB; horizon: RGB; exposure: number; sun: RGB | null; sun_col: RGB | null; stars: boolean };
export type SetJ = { light: string; sky?: SkyJ; marks?: { chimneys?: V3[]; [k: string]: unknown }; [k: string]: unknown };

const camLoc = (cam: CamJ): V3 => { const m = cam.frames["1"].m; return [m[0][3], m[1][3], m[2][3]]; };
const camFwd = (cam: CamJ): V3 => { const m = cam.frames["1"].m; return [-m[0][2], -m[1][2], -m[2][2]]; };
/** screen y of the true horizon (a far point at eye height straight ahead) */
export const horizonY = (cam: CamJ) => {
  const L = camLoc(cam), f = camFwd(cam), n = Math.hypot(f[0], f[1]) || 1;
  return project(cam, [L[0] + (f[0] / n) * 4000, L[1] + (f[1] / n) * 4000, L[2]]).y;
};

// ================================================================ sky
/** a deck of clouds from a travelling noise field (soft, never repeating shapes): flat shaded body, sun-lit crowns.
 *  freq = noise frequency (x, y): a higher y squashes the clouds (the perspective of a deck near the horizon). */
const CloudDeck: React.FC<{ id: string; T: number; speed: number; top: number; bottom: number; freq: [number, number]; cover: number;
  lit: string; shade: string; seed: number; op?: number; litDx?: number }> = ({ id, T, speed, top, bottom, freq, cover, lit, shade, seed, op = 1, litDx = 0 }) => {
  const s = Math.abs(T * speed), K = 6.5, th = 0.6 - 0.2 * cover;
  const H = Math.max(10, bottom - top), fade = `linear-gradient(to bottom, transparent 0%, #000 12%, #000 72%, transparent 100%)`;
  return (
    <div style={{ position: "absolute", left: 0, top, width: 1080, height: H, overflow: "hidden", opacity: op, transform: speed < 0 ? "scaleX(-1)" : undefined,
      WebkitMaskImage: fade, maskImage: fade }}>
      <svg width={0} height={0} style={{ position: "absolute" }}>
        <defs>
          <filter id={id} x="0" y="0" width="100%" height="100%" colorInterpolationFilters="sRGB">
            <feTurbulence type="fractalNoise" baseFrequency={`${freq[0]} ${freq[1]}`} numOctaves={5} seed={seed} result="n" />
            <feColorMatrix in="n" type="matrix" result="a" values={`0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  ${K} 0 0 0 ${-K * th}`} />
            <feFlood floodColor={shade} result="fs" />
            <feComposite in="fs" in2="a" operator="in" result="body" />
            <feOffset in="a" dx={litDx} dy={Math.round(10 + 40 * freq[1] / 0.01)} result="ad" />
            <feComposite in="a" in2="ad" operator="out" result="crown" />
            <feGaussianBlur in="crown" stdDeviation={6} result="crownb" />
            <feFlood floodColor={lit} result="fl" />
            <feComposite in="fl" in2="crownb" operator="in" result="litc" />
            <feComposite in="litc" in2="a" operator="in" result="litin" />
            <feMerge><feMergeNode in="body" /><feMergeNode in="litin" /></feMerge>
          </filter>
        </defs>
      </svg>
      <div style={{ position: "absolute", left: -s - 120, top: -40, width: 1320 + s, height: H + 80, filter: `url(#${id})` }} />
    </div>
  );
};

export const Sky: React.FC<{
  cam: CamJ; sky: SkyJ; T: number;
  cover?: number;   // 0 clear .. 0.5 fair-weather cumulus .. 1 heavy overcast
  wind?: number;    // cloud drift (1 = gentle breeze; negative = right to left)
  seed?: number; dark?: boolean;
}> = ({ cam, sky, T, cover = 0.45, wind = 1, seed = 1, dark }) => {
  const hy = horizonY(cam);
  const L = camLoc(cam);
  const night = dark ?? sky.stars;
  // the plate was rendered at this exposure: the 2D sky must match it
  const ex = 2 ** (sky.exposure ?? 0), zen: RGB = sky.zenith.map((c) => c * ex) as RGB, hor: RGB = sky.horizon.map((c) => c * ex) as RGB;
  const sunC: RGB = sky.sun_col ?? [0.8, 0.85, 1];
  const sun = sky.sun ? project(cam, [L[0] + sky.sun[0] * 5000, L[1] + sky.sun[1] * 5000, L[2] + sky.sun[2] * 5000]) : null;
  const sunOn = sun && !sun.behind;
  // where the sun is on screen relative to frame centre: clouds are lit from that side
  const sdx = sunOn ? clamp01(Math.abs(sun!.x - 540) / 900) * Math.sign(sun!.x - 540) : 0;
  const lit = night ? css(lerp3(zen, [0.35, 0.4, 0.55], 0.6), 1.2) : css(lerp3(sunC, [1, 0.97, 0.92], 0.55), 1.15);
    const shade = night ? css(lerp3(zen, [0.02, 0.025, 0.04], 0.5)) : css(lerp3(lerp3(zen, hor, 0.45), [0.45, 0.42, 0.5], 0.35 + 0.3 * cover), 0.95 - 0.35 * cover);
  return (
    <AbsoluteFill>
      <svg width={1080} height={1920} style={{ position: "absolute", left: 0, top: 0 }}>
        <defs>
          <linearGradient id="skyg" x1="0" y1="0" x2="0" y2="1920" gradientUnits="userSpaceOnUse">
            <stop offset="0" stopColor={css(zen, 0.85)} />
            <stop offset={clamp01((hy - 500) / 1920)} stopColor={css(zen)} />
            <stop offset={clamp01(hy / 1920)} stopColor={css(hor)} />
            <stop offset="1" stopColor={css(hor, 0.9)} />
          </linearGradient>
          {sunOn && <radialGradient id="sung" cx={sun!.x} cy={sun!.y} r={900} gradientUnits="userSpaceOnUse">
            <stop offset="0" stopColor={css(lerp3(sunC, [1, 1, 1], 0.6), 1.3)} stopOpacity={night ? 0.5 : 1} />
            <stop offset="0.06" stopColor={css(sunC, 1.2)} stopOpacity={night ? 0.35 : 0.8} />
            <stop offset="0.4" stopColor={css(sunC)} stopOpacity={0.25} />
            <stop offset="1" stopColor={css(sunC)} stopOpacity={0} />
          </radialGradient>}
        </defs>
        <rect width={1080} height={1920} fill="url(#skyg)" />
        {night && Array.from({ length: 140 }).map((_, i) => {
          const y = hash(i, 2) * Math.max(0, hy - 120);
          return <circle key={i} cx={hash(i, 1) * 1080} cy={y} r={0.8 + 1.6 * hash(i, 3) ** 3}
            fill="#eef2ff" opacity={(0.35 + 0.5 * hash(i, 4)) * (0.75 + 0.25 * Math.sin(T * (1 + 3 * hash(i, 5)) + i))} />;
        })}
        {sunOn && <rect width={1080} height={1920} fill="url(#sung)" style={{ mixBlendMode: "screen" }} />}
        {/* horizon haze band: blends the 2D sky into the plate's far hills */}
        <rect y={hy - 220} width={1080} height={320} fill={css(hor)} opacity={0.35} style={{ filter: "blur(30px)" }} />
      </svg>
      {/* high deck (big, faster, overhead) and low deck (small, squashed, slow, near the horizon) */}
      <CloudDeck id={`cdh${seed}`} T={T} speed={14 * wind} top={-60} bottom={hy - 380} freq={[0.0017, 0.0042]} cover={cover}
        lit={lit} shade={shade} seed={seed * 7 + 1} litDx={-14 * sdx} />
      <CloudDeck id={`cdl${seed}`} T={T} speed={6 * wind} top={hy - 620} bottom={hy + 20} freq={[0.0032, 0.011]} cover={cover * 0.9}
        lit={lit} shade={shade} seed={seed * 7 + 2} op={0.85} litDx={-8 * sdx} />
      <svg width={1080} height={1920} style={{ position: "absolute", left: 0, top: 0 }}>
        <rect y={hy - 160} width={1080} height={220} fill={css(hor)} opacity={0.3} style={{ filter: "blur(26px)" }} />
      </svg>
    </AbsoluteFill>
  );
};

// ================================================================ wind
/** veg.png warped by a travelling noise field (gusts rolling across). amount = sway in px at 1080 wide. */
export const Wind: React.FC<{ dir: string; T: number; amount?: number; speed?: number; id?: string; seed?: number }> =
  ({ dir, T, amount = 5, speed = 40, id = "wind", seed = 2 }) => {
    // the noise is evaluated in the wrapper's own coordinates: moving the wrapper left while moving the image right by
    // the same amount keeps the picture still and slides the noise (= the gust) through it
    const s = T * speed;
    const gust = 0.7 + 0.3 * Math.sin(T * 0.83 + seed) + 0.15 * Math.sin(T * 2.1 + 1.7);
    return (
      <AbsoluteFill>
        <svg width={0} height={0} style={{ position: "absolute" }}>
          <defs>
            <filter id={id} x="-3%" y="-3%" width="106%" height="106%" colorInterpolationFilters="sRGB">
              <feTurbulence type="fractalNoise" baseFrequency="0.0045 0.009" numOctaves={2} seed={seed} result="n" />
              {/* sway is mostly sideways: squeeze the vertical channel toward neutral */}
              <feColorMatrix in="n" type="matrix" result="m" values={"1 0 0 0 0  0 0.35 0 0 0.325  0 0 1 0 0  0 0 0 0 1"} />
              <feDisplacementMap in="SourceGraphic" in2="m" scale={amount * 2.6 * gust} xChannelSelector="R" yChannelSelector="G" />
            </filter>
          </defs>
        </svg>
        <div style={{ position: "absolute", left: -s, top: 0, width: 1080 + s, height: 1920, filter: `url(#${id})` }}>
          <Img src={staticFile(`${dir}/veg.png`)} style={{ position: "absolute", left: s, top: 0, width: 1080, height: 1920, objectFit: "cover" }} />
        </div>
      </AbsoluteFill>
    );
  };

// ================================================================ foreground plants
const PLANT_COLS: Record<string, [string, string, string]> = {
  // base, tip, seed heads
  golden: ["#1a2109", "#6f7424", "#c79a45"], noon: ["#173010", "#6f9a36", "#c8b46a"], morning: ["#16290f", "#5d8a3a", "#b8b080"],
  dawn: ["#141a14", "#4d5a3a", "#8c7c6a"], dusk: ["#0d0f10", "#3a3a2a", "#6a5a48"], overcast: ["#18241a", "#55664a", "#8c8a6a"],
  night_moon: ["#05080c", "#16222c", "#2a3440"], storm: ["#06090b", "#18232a", "#2c3236"], candle: ["#0a0805", "#2a2010", "#4a3820"],
  dry: ["#2a200e", "#9a7f40", "#d8b870"], snow: ["#2a2c30", "#8a8e96", "#d0d4dc"],
};

/** tall grass / reeds / weeds in front of the lens. side: which bottom corners. h = height in px. blur = depth of field. */
export const FgPlants: React.FC<{
  T: number; side?: "left" | "right" | "both"; n?: number; h?: number; light?: string; wind?: number; blur?: number;
  seed?: number; kind?: "grass" | "reeds" | "weeds"; cols?: [string, string, string]; width?: number;
}> = ({ T, side = "both", n = 46, h = 420, light = "golden", wind = 1, blur = 3, seed = 1, kind = "grass", cols, width = 300 }) => {
  const [c0, c1, c2] = cols ?? PLANT_COLS[light] ?? PLANT_COLS.golden;
  const sides = side === "both" ? [-1, 1] : [side === "left" ? -1 : 1];
  const gid = `fgp${seed}`;
  return (
    <svg width={1080} height={1920} style={{ position: "absolute", left: 0, top: 0, overflow: "visible", filter: blur ? `blur(${blur}px)` : undefined }}>
      <defs><linearGradient id={gid} x1="0" y1="1" x2="0" y2="0"><stop offset="0" stopColor={c0} /><stop offset="1" stopColor={c1} /></linearGradient></defs>
      {sides.map((sd) => Array.from({ length: n }).map((_, i) => {
        const k = seed * 53 + i * 3 + (sd > 0 ? 1000 : 0), r = hash(k, 1);
        const bx = sd < 0 ? -40 + width * r ** 1.6 : 1120 - width * r ** 1.6;
        const bh = h * (0.45 + 0.7 * hash(k, 2)) * (1 - 0.6 * r);
        const bw = (kind === "reeds" ? 10 : 8) + 12 * hash(k, 3);
        const lean = (sd < 0 ? -1 : 1) * (0.02 + 0.2 * hash(k, 4)) * (hash(k, 8) > 0.2 ? 1 : -0.6);
        const sway = wind * (0.07 * Math.sin(T * 1.6 + bx * 0.012 + hash(k, 5) * 2) + 0.045 * Math.sin(T * 3.7 + i) + 0.05 * Math.sin(T * 0.7 + bx * 0.004));
        const bend = bh * (lean + sway), tipX = bx + bend, tipY = 1940 - bh;
        const cx = bx + bend * 0.25, cy = 1940 - bh * 0.6;
        const d = `M${bx - bw},1945 Q${cx - bw * 0.6},${cy} ${tipX},${tipY} Q${cx + bw * 0.6},${cy} ${bx + bw},1945 Z`;
        const head = (kind !== "weeds" && hash(k, 6) > 0.62) || (kind === "reeds" && hash(k, 6) > 0.3);
        return <g key={k}>
          <path d={d} fill={`url(#${gid})`} opacity={0.92} />
          {head && (kind === "reeds"
            ? <ellipse cx={tipX - bend * 0.06} cy={tipY + bh * 0.1} rx={bw * 0.8} ry={bh * 0.09} fill={c2} transform={`rotate(${(bend / bh) * 40} ${tipX} ${tipY})`} />
            : Array.from({ length: 5 }).map((_, j) => <ellipse key={j} cx={tipX - bend * 0.03 * j + (j % 2 ? 5 : -5)} cy={tipY + 11 * j} rx={4} ry={9} fill={c2}
              transform={`rotate(${(j % 2 ? 25 : -25) + (bend / bh) * 40} ${tipX} ${tipY + 11 * j})`} />))}
          {kind === "weeds" && hash(k, 7) > 0.55 && <circle cx={tipX} cy={tipY} r={bw * 0.9} fill={c2} />}
        </g>;
      }))}
    </svg>
  );
};

// ================================================================ smoke from every chimney in view
export const ChimneySmoke: React.FC<{ cam: CamJ; T: number; at: V3[]; col?: string; op?: number; wind?: number; max?: number }> =
  ({ cam, T, at, col = "#b9b2a8", op = 0.75, wind = 0.9, max = 6 }) => {
    const vis = at.map((p, i) => ({ i, P: project(cam, p) })).filter(({ P }) => !P.behind && P.x > -200 && P.x < 1280 && P.y > -300 && P.depth < 90)
      .sort((a, b) => a.P.depth - b.P.depth).slice(0, max);
    return <>{vis.map(({ i, P }) => (
      <Smoke key={i} id={`chs${i}`} x={P.x} y={P.y} s={Math.max(6, P.ppm)} T={T + i * 1.7} col={col} op={op * (P.depth > 40 ? 0.6 : 1)} rise={4} wind={wind} />
    ))}</>;
  };

// ================================================================ animals
/** a chicken, ~0.45 m tall: body, tail, comb, beak, legs; pecks (head down) and struts. Drawn facing right. */
const Chicken: React.FC<{ x: number; y: number; s: number; peck: number; step: number; flip: boolean; col: string; filter?: string }> =
  ({ x, y, s, peck, step, flip, col, filter }) => {
    const u = s * 0.01;
    const hx = 22 + 14 * peck, hy = -36 + 30 * peck;
    const legA = Math.sin(step) * 5, legB = -Math.sin(step) * 5;
    return (
      <g transform={`translate(${x} ${y}) scale(${flip ? -u : u} ${u})`} style={{ filter }}>
        <line x1={-3} y1={-12} x2={-3 + legA} y2={0} stroke="#c88a2a" strokeWidth={2.4} strokeLinecap="round" />
        <line x1={5} y1={-12} x2={5 + legB} y2={0} stroke="#c88a2a" strokeWidth={2.4} strokeLinecap="round" />
        <path d="M-18,-26 Q-30,-46 -24,-52 Q-14,-40 -10,-30 Z" fill={col} />
        <ellipse cx={0} cy={-22} rx={19} ry={13} fill={col} />
        <path d="M-12,-24 Q0,-14 12,-22" stroke="rgba(0,0,0,0.18)" strokeWidth={3} fill="none" />
        <path d={`M8,-28 Q${hx - 6},${hy + 6} ${hx},${hy}`} stroke={col} strokeWidth={10} fill="none" strokeLinecap="round" />
        <circle cx={hx} cy={hy} r={6.5} fill={col} />
        <path d={`M${hx - 3},${hy - 6} q2,-6 4,0 q2,-6 4,0`} fill="#c8282a" />
        <path d={`M${hx + 5},${hy - 1} l7,2 l-7,2 Z`} fill="#e0a030" />
        <circle cx={hx + 1.5} cy={hy - 1.5} r={1.4} fill="#111" />
        <ellipse cx={hx + 1} cy={hy + 6} rx={2} ry={3} fill="#c8282a" />
      </g>
    );
  };

const CHICKEN_COLS = ["#f2ece0", "#b0652a", "#7a4520", "#efe6d2", "#2a2420", "#c98a4a"];

/** chickens wandering around world points: each struts a small loop, stops, pecks. area = [x0, x1, y0, y1] (m) */
export const Critters: React.FC<{ cam: CamJ; T: number; area: [number, number, number, number]; n?: number; seed?: number; light?: string; z?: number }> =
  ({ cam, T, area, n = 5, seed = 1, light = "none", z = 0 }) => {
    const items = Array.from({ length: n }).map((_, i) => {
      const k = seed * 31 + i;
      const cx = area[0] + (area[1] - area[0]) * hash(k, 1), cy = area[2] + (area[3] - area[2]) * hash(k, 2);
      // walk in bursts: a slow ellipse around the home spot, pausing to peck
      const cyc = 3.2 + 2 * hash(k, 3), ph = (T + hash(k, 4) * cyc) % cyc, moving = ph < cyc * 0.45;
      const ang = hash(k, 5) * 6.28 + 0.35 * (Math.floor((T + hash(k, 4) * cyc) / cyc) + (moving ? ph / (cyc * 0.45) : 1));
      const R = 0.5 + 0.6 * hash(k, 6);
      const at: V3 = [cx + R * Math.cos(ang), cy + R * Math.sin(ang), z];
      const ahead: V3 = [cx + R * Math.cos(ang + 0.05), cy + R * Math.sin(ang + 0.05), z];
      const P = project(cam, at), Q = project(cam, ahead);
      const peck = moving ? 0.15 * Math.max(0, Math.sin(T * 6 + i)) : Math.max(0, Math.sin(T * 5.5 + i * 2)) ** 3;
      return { i, P, flip: Q.x < P.x, peck, step: moving ? T * 14 : 0, col: CHICKEN_COLS[k % CHICKEN_COLS.length] };
    }).filter((c) => !c.P.behind).sort((a, b) => b.P.depth - a.P.depth);
    const f = CAST_LIGHT[light] ?? (light === "none" ? undefined : light);
    return <>
      {items.map((c) => <ContactShadow key={`sh${c.i}`} x={c.P.x} y={c.P.y} ppm={c.P.ppm} op={0.35} w={0.22} />)}
      <svg width={1080} height={1920} style={{ position: "absolute", left: 0, top: 0, overflow: "visible" }}>
        {items.map((c) => <Chicken key={c.i} x={c.P.x} y={c.P.y} s={c.P.ppm * 0.45} peck={c.peck} step={c.step} flip={c.flip} col={c.col} filter={f === "none" ? undefined : f} />)}
      </svg>
    </>;
  };

// ================================================================ background people
export type WalkerSpec = { look: Look; from: V2; to: V2; t0?: number; speed?: number; z?: number };
/** villagers crossing in the background, each at its own pace (they loop if the shot is longer than the walk) */
export const Walkers: React.FC<{ cam: CamJ; T: number; list: WalkerSpec[]; light?: string }> = ({ cam, T, list, light = "none" }) => {
  const people = list.map((w, i) => {
    const L = Math.hypot(w.to[0] - w.from[0], w.to[1] - w.from[1]), V = w.speed ?? 1.0;
    const d = Math.max(0, T - (w.t0 ?? 0)) * V, s = d % (L + 0.001), u = s / L;
    const at: V3 = [w.from[0] + (w.to[0] - w.from[0]) * u, w.from[1] + (w.to[1] - w.from[1]) * u, w.z ?? 0];
    return { i, w, at, d, dir: [w.to[0] - w.from[0], w.to[1] - w.from[1]] as V2, depth: project(cam, at).depth };
  }).sort((a, b) => b.depth - a.depth);
  return <>{people.map(({ i, w, at, d, dir }) => (
    <Actor key={i} cam={cam} at={at} look={w.look} dir={dir} light={light} shadow={0.35}
      pose={{ t: T + i * 3.1, dist: d, walk: 1, lookX: 0.45, blink: ((T + i * 1.3) % 3.9) < 0.1 }} />
  ))}</>;
};

/** the plate stack with living layers: back.png + swaying veg.png when the set has the "wind" layer, else plate.png */
export const LivingPlate: React.FC<{ dir: string; T: number; wind?: number; id?: string }> = ({ dir, T, wind = 5, id = "wind" }) => (
  <AbsoluteFill>
    <Img src={staticFile(`${dir}/back.png`)} style={{ position: "absolute", left: 0, top: 0, width: 1080, height: 1920, objectFit: "cover" }} />
    <Wind dir={dir} T={T} amount={wind} id={id} />
  </AbsoluteFill>
);
