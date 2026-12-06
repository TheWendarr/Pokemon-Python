// Render the battle effect sprite sheets in pkmn/game/fx/.
//
//   ~/.local/node/bin/node tools/make_battle_fx.js [outDir] [--preview dir]
//
// Every effect follows docs/ANIMATIONS.md. Sheets are drawn at art
// resolution (1 px = 1 art pixel; the game upscales x4) on a transparent
// background, using codixel's helpers (tools/vendor/codixel/pixel.js):
// Flame for fire, Breath for beams, Smoke for clouds, hueRamp for
// palettes, ordered dither for fades. fx.json describes every animation:
//
//   file, x, y        where the strip starts in the PNG
//   w, h, frames      frame size and count (frames run left to right)
//   anchor [ax, ay]   the frame pixel placed on the effect's target point
//   rate              game frames (60 fps) per sheet frame
//   impact            sheet frame where the hit lands (impacts/beams)
//   loop              true for looping strips (projectiles, burn...)
//   to [x, y]         beams only: the target point, in frame pixels
"use strict";

const path = require("path");
const fs = require("fs");
const P = require(path.join(__dirname, "vendor", "codixel", "pixel.js"));

const OUT = process.argv[2] && !process.argv[2].startsWith("--")
  ? process.argv[2] : path.join(__dirname, "..", "pkmn", "game", "fx");
const PREVIEW = process.argv.includes("--preview")
  ? process.argv[process.argv.indexOf("--preview") + 1] : null;

// ── palettes ─────────────────────────────────────────────────────────
// [hue, saturation, [darkest, lightest]] per type; hueRamp shifts the
// dark end cool and the light end warm.
const TYPE_HUE = {
  normal: [45, 0.18, [0.3, 0.92]], fighting: [22, 0.75, [0.2, 0.75]],
  flying: [215, 0.45, [0.35, 0.92]], poison: [285, 0.55, [0.18, 0.75]],
  ground: [35, 0.5, [0.18, 0.72]], rock: [40, 0.22, [0.2, 0.72]],
  bug: [75, 0.65, [0.18, 0.7]], ghost: [270, 0.4, [0.1, 0.62]],
  steel: [210, 0.14, [0.3, 0.95]], fire: [22, 0.9, [0.2, 0.78]],
  water: [212, 0.75, [0.2, 0.82]], grass: [105, 0.6, [0.16, 0.68]],
  electric: [52, 0.95, [0.3, 0.85]], psychic: [330, 0.7, [0.3, 0.85]],
  ice: [190, 0.6, [0.35, 0.94]], dragon: [262, 0.65, [0.18, 0.72]],
  dark: [280, 0.25, [0.06, 0.45]], fairy: [335, 0.6, [0.45, 0.92]],
};
const TYPES = Object.keys(TYPE_HUE);
const WHITE = [255, 255, 255];

function ramp(type, n = 6) {
  const [hue, sat, light] = TYPE_HUE[type];
  return P.hueRamp(n, { hue, sat, light, shift: 40 }).map(P.unpack);
}

// ── small drawing helpers ────────────────────────────────────────────
const TAU = Math.PI * 2;
const R = (seed) => P.rng(seed);

// Draw only where the ordered-dither threshold is under `k` (a fade).
function dset(b, x, y, c, k = 1) {
  if (k >= 1 || P.bt(Math.round(x), Math.round(y)) < k) b.pset(x, y, c);
}

function dline(b, x0, y0, x1, y1, c, w = 1, k = 1) {
  const n = Math.max(1, Math.ceil(Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0))));
  const h = (w - 1) / 2;
  for (let i = 0; i <= n; i++) {
    const x = x0 + ((x1 - x0) * i) / n, y = y0 + ((y1 - y0) * i) / n;
    for (let yy = Math.round(y - h); yy <= Math.round(y + h); yy++)
      for (let xx = Math.round(x - h); xx <= Math.round(x + h); xx++) dset(b, xx, yy, c, k);
  }
}

// A slash: thick in the middle, tapering to a point at both ends.
function slash(b, x0, y0, x1, y1, w, c, hi, k = 1) {
  const n = Math.ceil(Math.hypot(x1 - x0, y1 - y0));
  for (let i = 0; i <= n; i++) {
    const u = i / n, x = x0 + (x1 - x0) * u, y = y0 + (y1 - y0) * u;
    const ww = Math.max(0.5, w * Math.sin(Math.PI * u));
    b.blob(x, y, ww, c, k);
  }
  for (let i = 1; i < n; i++) {
    const u = i / n;
    if (Math.sin(Math.PI * u) > 0.5) dset(b, x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, hi, k);
  }
}

function starPoly(cx, cy, n, r0, r1, rot = 0) {
  const pts = [];
  for (let i = 0; i < n * 2; i++) {
    const a = rot + (i * Math.PI) / n, r = i % 2 ? r1 : r0;
    pts.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]);
  }
  return pts;
}

function sparkle(b, x, y, arm, c, core = WHITE, k = 1) {
  for (let i = -arm; i <= arm; i++) {
    dset(b, x + i, y, i === 0 ? core : c, k);
    dset(b, x, y + i, i === 0 ? core : c, k);
  }
}

function heart(b, cx, cy, s, c) {
  b.blob(cx - s * 0.5, cy - s * 0.2, s * 0.55, c);
  b.blob(cx + s * 0.5, cy - s * 0.2, s * 0.55, c);
  b.poly([[cx - s * 1.02, cy - s * 0.05], [cx + s * 1.02, cy - s * 0.05], [cx, cy + s]], c);
}

// Generic particle system: simulate, then draw each particle by kind.
function particles(seed, n, opt) {
  const r = R(seed), list = [];
  for (let i = 0; i < n; i++) {
    const a = opt.angle ? opt.angle(r, i) : r() * TAU;
    const sp = opt.speed[0] + r() * (opt.speed[1] - opt.speed[0]);
    list.push({
      x: opt.x + Math.cos(a) * (opt.r0 || 0), y: opt.y + Math.sin(a) * (opt.r0 || 0),
      vx: Math.cos(a) * sp, vy: Math.sin(a) * sp + (opt.vy0 || 0),
      life: opt.life[0] + r() * (opt.life[1] - opt.life[0]),
      ph: r() * TAU, size: opt.size ? opt.size(r) : 1, born: opt.born ? opt.born(r, i) : 0,
      spin: (r() - 0.5) * 0.8,
    });
  }
  return list;
}

function stepParticles(list, f, opt) {
  for (const p of list) {
    if (f < p.born) continue;
    p.x += p.vx;
    p.y += p.vy;
    p.vy += opt.gravity || 0;
    p.vx *= opt.drag ?? 0.86;
    p.vy *= opt.drag ?? 0.86;
    if (opt.floor !== undefined && p.y > opt.floor && p.vy > 0) {
      p.y = opt.floor;
      p.vy *= -0.35;
      p.vx *= 0.6;
    }
    if (opt.sway) p.x += Math.sin(f * 0.6 + p.ph) * opt.sway;
  }
}

// ── impact bursts (spec 2.1) ─────────────────────────────────────────
// 48x48, 12 frames at 2 game frames each; impact on frame 1.
const IMP = { w: 48, h: 48, frames: 12, rate: 2, impact: 1 };

const IMPACT_STYLE = {
  normal: { parts: "streak", n: 10, speed: [2.6, 3.6], contact: (b, c, C) => {
    b.poly(starPoly(c, c, 4, 11, 3, Math.PI / 4), C[4]);
    b.poly(starPoly(c, c, 4, 8, 2, Math.PI / 4), WHITE);
  } },
  fighting: { parts: "chip", n: 12, speed: [2, 3.4], dir: 0.6, contact: (b, c, C) => {
    b.poly(starPoly(c, c, 7, 12, 6, 0.3), C[2]);
    b.poly(starPoly(c, c, 7, 9, 4, 0.3), C[4]);
    b.blob(c, c, 3, WHITE);
    for (const dy of [-5, 0, 5]) dline(b, c - 22, c + dy + 4, c - 13, c + dy + 2, C[4]);
  } },
  flying: { parts: "feather", n: 7, speed: [1.4, 2.4], gravity: 0.06, sway: 0.6, contact: (b, c, C) => {
    slash(b, c - 12, c - 10, c + 12, c + 10, 2.2, C[4], WHITE);
    slash(b, c + 12, c - 10, c - 12, c + 10, 2.2, C[4], WHITE);
  } },
  poison: { parts: "drop", n: 10, speed: [1.6, 2.8], gravity: 0.22, bubbles: 2, contact: (b, c, C) => {
    b.blob(c, c, 8, C[2]);
    const r = R(7);
    for (let i = 0; i < 7; i++) {
      const a = (i / 7) * TAU + r() * 0.4, d = 8 + r() * 4;
      b.blob(c + Math.cos(a) * d, c + Math.sin(a) * d, 2 + r() * 2, C[2]);
    }
    b.blob(c - 2, c - 2, 4, C[4]);
  } },
  ground: { parts: "clod", n: 9, speed: [1.6, 2.6], gravity: 0.28, up: true, floor: 40, contact: (b, c, C) => {
    for (let i = 0; i < 6; i++) b.blob(c - 12 + i * 5, c + 10 - (i % 2) * 3, 5, i % 2 ? C[2] : C[3]);
    b.blob(c, c + 4, 6, C[3]);
  } },
  rock: { parts: "shard", n: 9, speed: [1.8, 3], gravity: 0.3, floor: 42, contact: (b, c, C) => {
    const r = R(3);
    for (let i = 0; i < 5; i++) {
      const a = (i / 5) * TAU, d = 4 + r() * 2;
      const x = c + Math.cos(a) * d, y = c + Math.sin(a) * d;
      b.poly([[x - 4, y], [x, y - 5], [x + 4, y - 1], [x + 1, y + 4]], C[2]);
      b.poly([[x - 2, y - 1], [x, y - 3], [x + 2, y - 1]], C[4]);
    }
  } },
  bug: { parts: "fleck", n: 10, speed: [1, 2], contact: (b, c, C) => {
    for (const o of [-6, 0, 6]) slash(b, c - 10 + o, c - 12, c + 6 + o, c + 12, 1.6, C[3], C[5]);
  } },
  ghost: { parts: "wisp", n: 7, speed: [0.5, 1.2], gravity: -0.08, fadeIn: true, contact: (b, c, C, f) => {
    const k = Math.min(1, (f + 1) / 3);
    b.blob(c, c, 11, C[2], k * 0.8, 0.5);
    for (let i = 0; i < 4; i++) b.blob(c - 8 + i * 5, c - 10, 2.4, C[2], k);
    b.blob(c, c + 1, 6, C[4], k * 0.8, 0.4);
    b.rect(c - 5, c - 3, c - 3, c + 1, C[0]);
    b.rect(c + 3, c - 3, c + 5, c + 1, C[0]);
  } },
  steel: { parts: "spark", n: 12, speed: [2.6, 3.8], gravity: 0.25, contact: (b, c, C, f) => {
    slash(b, c - 13, c - 13, c + 13, c + 13, 2, C[3], WHITE);
    slash(b, c + 13, c - 13, c - 13, c + 13, 2, C[3], WHITE);
    const g = -13 + f * 9;
    sparkle(b, c + g, c + g, 3, C[5]);
  } },
  fire: { parts: "ember", n: 9, speed: [0.6, 1.4], gravity: -0.12, flame: true },
  water: { parts: "drop", n: 12, speed: [1.6, 2.8], gravity: 0.24, up: true, ripple: true, contact: (b, c, C) => {
    const base = c + 8;
    for (let i = -4; i <= 4; i++) {
      const x = c + i * 3, hgt = 8 + (4 - Math.abs(i)) * 2.2;
      b.poly([[x - 2, base], [x, base - hgt], [x + 2, base]], i % 2 ? C[3] : C[4]);
    }
    b.blob(c, base, 9, C[2], 1, 0, 0.35);
  } },
  grass: { parts: "leaf", n: 8, speed: [1.2, 2.2], gravity: 0.05, sway: 0.5, contact: (b, c, C, f) => {
    const u = Math.min(1, (f + 1) / 2);
    slash(b, c - 16, c - 6, c - 16 + 32 * u, c + 6, 2, C[2], C[4]);
    if (f >= 1) slash(b, c - 16, c + 6, c + 16, c - 6, 2, C[2], C[4]);
  } },
  electric: { parts: "spark", n: 12, speed: [2.4, 3.6], gravity: 0.1, crackle: true, contact: (b, c, C) => {
    let x = c + 4, y = 0;
    const r = R(5);
    while (y < c) {
      const ny = Math.min(c, y + 4 + r() * 4), nx = ny >= c ? c : c + (r() - 0.5) * 10;
      dline(b, x, y, nx, ny, C[3], 3);
      dline(b, x, y, nx, ny, WHITE, 1);
      x = nx;
      y = ny;
    }
    b.blob(c, c, 5, C[4]);
    b.blob(c, c, 2.5, WHITE);
  } },
  psychic: { parts: "none", n: 0, speed: [0, 0], pulse: true },
  ice: { parts: "glitter", n: 12, speed: [1.8, 3], contact: (b, c, C) => {
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * TAU + 0.3, x1 = c + Math.cos(a) * 12, y1 = c + Math.sin(a) * 12;
      const px = -Math.sin(a) * 2.5, py = Math.cos(a) * 2.5;
      b.poly([[c + px, c + py], [x1, y1], [c - px, c - py]], C[3]);
      dline(b, c, c, x1, y1, C[5]);
    }
    b.blob(c, c, 3, WHITE);
  } },
  dragon: { parts: "scale", n: 9, speed: [1, 2], gravity: -0.02, contact: (b, c, C) => {
    const teal = [90, 210, 200];
    for (const o of [-7, 0, 7]) slash(b, c + 8 + o, c - 14, c - 8 + o, c + 14, 2, o ? C[3] : teal, WHITE);
  } },
  dark: { parts: "shard", n: 8, speed: [2, 3.2], gravity: 0.08, jaws: true },
  fairy: { parts: "sparkle", n: 8, speed: [1.6, 2.6], contact: (b, c, C) => {
    heart(b, c, c - 1, 9, C[3]);
    heart(b, c, c - 1, 6, C[5]);
    sparkle(b, c - 4, c - 4, 1, WHITE);
  } },
};

function drawParticle(b, p, kind, C, k, f) {
  const x = Math.round(p.x), y = Math.round(p.y);
  switch (kind) {
    case "streak": dline(b, x, y, x - p.vx * 2, y - p.vy * 2, k > 0.5 ? WHITE : C[4], 1, k); break;
    case "chip": b.rect(x, y, x + 2, y + 2, C[3]); dset(b, x, y, C[5], k); break;
    case "feather":
      dline(b, x - 2, y, x + 2, y - 1 + Math.round(Math.sin(f * 0.5 + p.ph)), C[5], 1, k);
      dset(b, x, y + 1, C[3], k); break;
    case "drop": dset(b, x, y, C[4], k); dset(b, x, y + 1, C[2], k); break;
    case "clod": b.blob(x, y, 1.4, C[2], k); dset(b, x - 1, y - 1, C[4], k); break;
    case "shard": b.poly([[x - 2, y], [x, y - 2], [x + 2, y + 1]], k > 0.4 ? C[3] : C[1]); break;
    case "fleck": dset(b, x, y, C[4], k); break;
    case "wisp": dline(b, x, y, x + Math.round(Math.sin(f * 0.4 + p.ph) * 2), y + 3, C[3], 1, k); break;
    case "spark": dline(b, x, y, x - p.vx, y - p.vy, k > 0.6 ? WHITE : C[4], 1, k); break;
    case "ember": dset(b, x, y, (f + p.ph * 3) % 4 < 2 ? C[5] : C[3], k); break;
    case "leaf":
      b.blob(x, y, 1.3, C[3], k, 0, 0.6);
      dset(b, x + Math.round(Math.cos(f * 0.5 + p.ph) * 1.5), y, C[1], k); break;
    case "glitter": sparkle(b, x, y, k > 0.5 ? 1 : 0, C[4], WHITE, k); break;
    case "scale": dset(b, x, y, C[4], k); dset(b, x + 1, y, [90, 210, 200], k); break;
    case "sparkle": sparkle(b, x, y, k > 0.5 ? 2 : 1, C[4], WHITE, k); break;
    default: break;
  }
}

function impactFrames(type) {
  const st = IMPACT_STYLE[type], C = ramp(type), c = 24, frames = [];
  const parts = particles(TYPES.indexOf(type) * 31 + 5, st.n, {
    x: c, y: c, r0: 6, speed: st.speed, life: [7, 11],
    angle: st.up ? (r) => -Math.PI / 2 + (r() - 0.5) * 2.2
      : st.dir ? (r) => (r() - 0.5) * TAU * 0.35 : undefined,
  });
  const flame = st.flame ? new P.Flame({ height: 22, width: 9, seed: 3, bits: 0 }) : null;
  for (let f = 0; f < IMP.frames; f++) {
    const b = new P.Buf(IMP.w, IMP.h);
    if (f >= 1) stepParticles(parts, f, { gravity: st.gravity, sway: st.sway, floor: st.floor });
    // contact shape: full on frames 0-2, then dissolving by dither
    if (st.flame) {
      const grow = Math.min(1, (f + 1) / 3), fade = f < 7 ? 1 : 1 - (f - 6) / 6;
      flame.o.height = 26 * grow * (0.6 + 0.4 * fade);
      const fb = new P.Buf(IMP.w, IMP.h);
      flame.draw(fb, c, c + 14, f * 0.09);
      for (let i = 0; i < fb.px.length; i++)
        if (fb.px[i] >>> 24 && P.bt(i % IMP.w, (i / IMP.w) | 0) < fade) b.px[i] = fb.px[i];
    } else if (st.pulse) {
      const rad = Math.max(2, 18 - f * 2.4), k = f < 8 ? 1 : 1 - (f - 7) / 5;
      b.ring(c, c, rad, 2, C[3], k);
      b.ring(c, c, rad + 2, 1, C[5], k * 0.8);
      if (f > 3) b.ring(c, c, Math.max(2, 18 - (f - 4) * 2.4), 1, C[4], k * 0.7);
    } else if (st.jaws) {
      // jaws snap shut by frame 3, then dissolve
      const close = P.ease.in(Math.min(1, f / 3)), k = f < 5 ? 1 : 1 - (f - 4) / 5;
      const gap = 14 * (1 - close), jb = new P.Buf(IMP.w, IMP.h);
      for (const [dir, y0, off] of [[1, c - 3 - gap, 0], [-1, c + 3 + gap, 2.75]]) {
        jb.poly([[c - 14, y0], [c + 14, y0], [c + 10, y0 - dir * 5], [c - 10, y0 - dir * 5]], C[1]);
        dline(jb, c - 13, y0 - dir * 1, c + 13, y0 - dir * 1, [150, 70, 200]);
        for (let i = 0; i < 5; i++) {
          const tx = c - 11 + off + i * 5;
          jb.poly([[tx - 2, y0], [tx + 2, y0], [tx, y0 + dir * 5]], WHITE);
        }
      }
      if (k > 0) for (let i = 0; i < jb.px.length; i++)
        if (jb.px[i] >>> 24 && P.bt(i % IMP.w, (i / IMP.w) | 0) < k) b.px[i] = jb.px[i];
    } else if (st.contact && f < 6) {
      const cb = new P.Buf(IMP.w, IMP.h);
      st.contact(cb, c, C, f);
      const k = f < 3 ? 1 : 1 - (f - 2) / 4;
      for (let i = 0; i < cb.px.length; i++)
        if (cb.px[i] >>> 24 && P.bt(i % IMP.w, (i / IMP.w) | 0) < k) b.px[i] = cb.px[i];
    }
    // white core flash on frames 1-2 (not for soft styles)
    if ((f === 1 || f === 2) && !st.fadeIn && !st.pulse) sparkle(b, c, c, f === 1 ? 5 : 3, C[5]);
    for (const p of parts) {
      if (f < 1 + p.born) continue;
      const age = (f - 1) / p.life;
      if (age >= 1) continue;
      drawParticle(b, p, st.parts, C, 1 - age * age, f);
    }
    if (st.bubbles && f >= 4) {
      for (let i = 0; i < st.bubbles; i++) {
        const bx = c - 6 + i * 10, by = c - 4 - (f - 4) * 2.2, pop = f > 9;
        if (pop) sparkle(b, bx, by, 1, C[5]);
        else b.ring(bx, by, 1.5, 1, C[4]);
      }
    }
    if (st.ripple && f >= 3) b.ring(c, c + 14, 4 + (f - 3) * 2, 1, C[4], 1 - (f - 3) / 9, 0.35);
    if (st.crackle && f >= 2 && f < 10) {
      const r = R(f * 13);
      for (let i = 0; i < 3; i++) {
        const a = r() * TAU, x0 = c + Math.cos(a) * 12, y0 = c + Math.sin(a) * 12;
        dline(b, x0, y0, x0 + (r() - 0.5) * 8, y0 + (r() - 0.5) * 8, C[4]);
      }
    }
    frames.push(b);
  }
  return frames;
}

// ── projectiles (spec 2.2) ───────────────────────────────────────────
// 32x32 loops of 6 frames, drawn flying toward the upper right along the
// player->foe line. The game flips both axes for the foe's attacks.
const PRJ = { w: 32, h: 32, frames: 6, rate: 3 };
const LINE = { from: [84, 100], to: [190, 62] };      // player front -> foe
const DIR = Math.atan2(LINE.to[1] - LINE.from[1], LINE.to[0] - LINE.from[0]);

function projectileFrames(type) {
  const C = ramp(type), c = 16, frames = [];
  const dx = Math.cos(DIR), dy = Math.sin(DIR);
  const back = (d) => [c - dx * d, c - dy * d];
  for (let f = 0; f < PRJ.frames; f++) {
    const b = new P.Buf(PRJ.w, PRJ.h), r = R(f + 1);
    const tail = (n, len, col, size = 1) => {
      for (let i = 1; i <= n; i++) {
        const d = (i / n) * len, [x, y] = back(d), j = Math.sin(f * 1.3 + i * 2.1) * (1 + d * 0.08);
        const k = 1 - i / (n + 1);
        if (size > 1 && i < n / 2) b.blob(x - dy * j, y + dx * j, size * k, col, k);
        else dset(b, x - dy * j, y + dx * j, i % 2 ? col : C[4], k);
      }
    };
    switch (type) {
      case "fire": {
        tail(10, 13, C[3], 3);
        b.blob(c, c, 5.5, C[2]);
        b.blob(c + 1, c - 1, 4, C[4]);
        b.blob(c + 1.5, c - 1.5, 2, C[5]);
        for (let i = 0; i < 3; i++) {                       // embers
          const [x, y] = back(4 + ((f * 3 + i * 5) % 12));
          dset(b, x + (r() - 0.5) * 6, y - 2 - ((f + i) % 3), C[5]);
        }
        break;
      }
      case "rock": {
        const a = f * (TAU / 6);
        const pts = [0, 1, 2, 3, 4].map((i) => [c + Math.cos(a + i * 1.3) * 5.5, c + Math.sin(a + i * 1.3) * 5]);
        b.poly(pts, C[2]);
        b.blob(c - 1, c - 1.5, 2.2, C[4]);
        tail(4, 8, C[3]);
        break;
      }
      case "steel": {
        b.poly(starPoly(c, c, 4, 7, 2, f * (Math.PI / 12)), C[3]);
        b.poly(starPoly(c, c, 4, 4, 1.5, f * (Math.PI / 12)), WHITE);
        dline(b, ...back(5), ...back(15), C[5]);
        break;
      }
      case "flying": {
        for (const s of [0, 1]) {
          const a0 = f * 0.9 + s * Math.PI;
          for (let i = 0; i < 8; i++) {
            const a = a0 + i * 0.22, rr = 6 + s;
            dset(b, c + Math.cos(a) * rr, c + Math.sin(a) * rr, i < 4 ? C[5] : C[3]);
          }
        }
        b.blob(c, c, 1.5, C[5]);
        break;
      }
      case "fighting": {
        const flat = 1 + (f % 3) * 0.3;
        for (let i = -5; i <= 5; i++) {
          const x = c + dy * i * flat * 0.9, y = c - dx * i * flat * 0.9;
          b.blob(x, y, 2.2 - Math.abs(i) * 0.25, Math.abs(i) < 3 ? C[4] : C[2]);
        }
        tail(5, 9, C[3]);
        break;
      }
      case "poison": {
        const wob = Math.sin(f * 1.05) * 0.8;
        b.blob(c, c, 5 + wob, C[1]);
        b.blob(c + 1, c - 1, 3.5 - wob * 0.5, C[3]);
        dset(b, c + 2, c - 2, C[5]);
        const [x, y] = back(6 + (f % 3) * 3);
        b.blob(x, y + 2 + (f % 3), 1.2, C[2]);
        break;
      }
      case "ground": {
        b.blob(c, c + 2, 6, C[2], 1, 0, 0.55);
        b.blob(c, c, 4, C[3], 1, 0, 0.7);
        for (let i = 0; i < 4; i++) dset(b, c - 6 + ((i * 4 + f * 2) % 12), c - 3 - (i % 2), C[4]);
        break;
      }
      case "bug": {
        for (let i = 0; i < 6; i++) {
          const a = f * 1.1 + i * 1.05, rr = 3 + (i % 3) * 2.2;
          const x = c + Math.cos(a) * rr - dx * i, y = c + Math.sin(a * 1.3) * rr - dy * i;
          b.rect(x, y, x + 2, y + 1, C[3]);
          dset(b, x, y - 1, C[5]);
        }
        break;
      }
      case "ghost": {
        const k = f % 2 ? 0.55 : 1;
        b.blob(c, c, 6, C[1], k, 0.5);
        b.blob(c, c, 3.5, C[3], k);
        dset(b, c - 1, c - 1, C[5], k);
        tail(5, 10, C[2]);
        break;
      }
      case "psychic": {
        for (let i = 0; i < 3; i++) {
          const rr = ((f + i * 2) % 6) + 2;
          b.ring(c, c, rr, 1, i === 0 ? C[4] : C[3], 1 - rr / 9);
        }
        b.blob(c, c, 2, C[5]);
        break;
      }
      case "dark": {
        b.ring(c, c, 5 + (f % 2), 2, C[0]);
        b.ring(c, c, 7 + (f % 2), 1, [150, 70, 200]);
        b.blob(c, c, 2, C[2]);
        break;
      }
      case "fairy": {
        b.blob(c, c, 4.5, C[3]);
        b.blob(c + 1, c - 1, 2.5, C[5]);
        for (let i = 0; i < 3; i++) {
          const [x, y] = back(6 + i * 4);
          sparkle(b, x + Math.sin(f + i) * 2, y + Math.cos(f + i) * 2, (f + i) % 2 ? 1 : 2, C[4]);
        }
        break;
      }
      case "grass": {
        for (let i = 0; i < 5; i++) {
          const a = f * 0.9 + i * 1.26, rr = 5;
          const x = c + Math.cos(a) * rr - dx * i * 1.5, y = c + Math.sin(a) * rr - dy * i * 1.5;
          b.blob(x, y, 1.8, C[3], 1, 0, 0.6);
          dset(b, x + 1, y, C[1]);
        }
        break;
      }
      default: {                                            // orb + trail
        tail(8, 12, C[3]);
        b.blob(c, c, 5, C[2]);
        b.blob(c + 0.5, c - 0.5, 3.5, C[4]);
        b.blob(c + 1, c - 1, 1.6, WHITE);
        sparkle(b, c, c, f % 2 ? 6 : 5, C[5], WHITE, 0.5);
      }
    }
    frames.push(b);
  }
  return frames;
}

// Charge-up (spec 2.2, frames 0-8): type particles converge and a glow grows.
const CHG = { w: 32, h: 32, frames: 6, rate: 2 };

function chargeFrames(type) {
  const C = ramp(type), c = 16, frames = [], r = R(TYPES.indexOf(type) + 77);
  const motes = Array.from({ length: 10 }, () => ({ a: r() * TAU, d: 12 + r() * 4 }));
  for (let f = 0; f < CHG.frames; f++) {
    const b = new P.Buf(CHG.w, CHG.h), u = (f + 1) / CHG.frames;
    for (const m of motes) {
      const d = m.d * (1 - u);
      dset(b, c + Math.cos(m.a) * d, c + Math.sin(m.a) * d, u > 0.5 ? C[5] : C[3]);
    }
    b.blob(c, c, 1 + 5 * u, C[3], 0.9, 0.6);
    b.blob(c, c, 0.5 + 3 * u, C[5]);
    frames.push(b);
  }
  return frames;
}

// ── beams (spec 2.2: water jet, ice beam, dragon breath, bolt) ───────
// Full-canvas overlays (256x192), one per direction. The game shifts
// them so `anchor` sits on the attacker's actual front point.
const BEAM = { w: 256, h: 192, rate: 2 };
const BEAM_COLS = {
  water: [[18, 40, 110], [36, 90, 196], [80, 150, 236], [150, 210, 252], [220, 244, 255], [255, 255, 255]],
  ice: [[40, 84, 150], [84, 156, 214], [150, 214, 244], [214, 246, 255], [255, 255, 255]],
  dragon: [[36, 10, 66], [90, 28, 150], [140, 64, 214], [70, 190, 196], [170, 252, 236], [255, 255, 255]],
};

function beamFrames(type, dir) {
  const S = dir === "up" ? LINE.from : [LINE.to[0] - 14, LINE.to[1] + 4];
  const T = dir === "up" ? LINE.to : [LINE.from[0] - 16, LINE.from[1] + 2];
  const ang = Math.atan2(T[1] - S[1], T[0] - S[0]), len = Math.hypot(T[0] - S[0], T[1] - S[1]) + 8;
  const frames = [], N = 16;
  if (type === "electric") {
    for (let f = 0; f < N; f++) {
      const b = new P.Buf(BEAM.w, BEAM.h), reach = Math.min(1, (f + 1) / 5);
      const tailCut = f >= 10 ? (f - 9) / 4 : 0;
      const seed = Math.floor(f / 1), r = R(seed * 7 + (dir === "up" ? 1 : 2));
      // midpoint-displaced jagged path, redrawn every frame
      let pts = [[0, 0], [1, 0]];
      for (let it = 0; it < 5; it++) {
        const nx = [];
        for (let i = 0; i < pts.length - 1; i++) {
          const a = pts[i], z = pts[i + 1];
          nx.push(a, [(a[0] + z[0]) / 2, (a[1] + z[1]) / 2 + (r() - 0.5) * 0.18 / (it + 1)]);
        }
        nx.push(pts[pts.length - 1]);
        pts = nx;
      }
      const world = pts.map(([u, v]) => [S[0] + Math.cos(ang) * u * len - Math.sin(ang) * v * len,
        S[1] + Math.sin(ang) * u * len + Math.cos(ang) * v * len, u]);
      const C = ramp("electric");
      for (let i = 0; i < world.length - 1; i++) {
        const [x0, y0, u] = world[i], [x1, y1] = world[i + 1];
        if (u > reach || u < tailCut) continue;
        dline(b, x0, y0, x1, y1, C[2], 3, 0.5);
        dline(b, x0, y0, x1, y1, C[4], 2);
        dline(b, x0, y0, x1, y1, WHITE, 1);
      }
      if (reach >= 1 && f < 11) {                          // branches at the end
        const e = world[world.length - 1];
        for (let k = 0; k < 3; k++) {
          const a = r() * TAU;
          dline(b, e[0], e[1], e[0] + Math.cos(a) * 8, e[1] + Math.sin(a) * 8, C[4]);
        }
        b.blob(e[0], e[1], 4, C[4], 0.8, 0.5);
      }
      frames.push(b);
    }
    return { frames, S, T, impact: 4 };
  }
  const br = new P.Breath({ length: Math.ceil(len), cols: BEAM_COLS[type], seed: 7 });
  const spread = type === "dragon" ? 0.2 : type === "water" ? 0.14 : 0.1;
  const STEPS = 10, reachAt = (f) => Math.min(1, ((f + 1) * STEPS * 2) / len);
  for (let f = 0; f < N; f++) {
    br.step(f < 10, STEPS);
    const b = new P.Buf(BEAM.w, BEAM.h);
    br.draw(b, S[0], S[1], ang - spread, ang + spread, f / 30, 1);
    if (type === "ice") {                                  // frost behind the beam
      const r = R(f + 3);
      for (let i = 0; i < 8; i++) {
        const u = r() * reachAt(f) * (f >= 10 ? 1 - (f - 10) / 6 : 1);
        if (u <= 0) continue;
        const x = S[0] + Math.cos(ang) * u * len + (r() - 0.5) * 10, y = S[1] + Math.sin(ang) * u * len + (r() - 0.5) * 10;
        sparkle(b, x, y, 1, [214, 246, 255]);
      }
    }
    if (type === "water") {                                // bubbles and foam
      const r = R(f + 9);
      for (let i = 0; i < 10; i++) {
        const u = r() * reachAt(f) * (f >= 10 ? 1 - (f - 10) / 6 : 1);
        const x = S[0] + Math.cos(ang) * u * len + (r() - 0.5) * 8, y = S[1] + Math.sin(ang) * u * len + (r() - 0.5) * 8;
        b.ring(x, y, 1.2, 1, [220, 244, 255]);
      }
    }
    frames.push(b);
  }
  return { frames, S, T, impact: Math.ceil(len / (STEPS * 2)) - 1 };
}

// ── status, stats and common sheets (spec 1.2, 1.8, 3.1, 3.2, 6.4) ───

function burstWhite() {                                // send-out burst
  const frames = [];
  for (let f = 0; f < 10; f++) {
    const b = new P.Buf(48, 48), c = 24, u = f / 9, k = 1 - u * u;
    const rr = 4 + 16 * P.ease.quad(u);
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * TAU + 0.2;
      dline(b, c + Math.cos(a) * rr * 0.4, c + Math.sin(a) * rr * 0.4,
        c + Math.cos(a) * rr, c + Math.sin(a) * rr, i % 2 ? [255, 244, 200] : WHITE, f < 4 ? 2 : 1, k);
    }
    if (f < 4) b.blob(c, c, 6 - f, WHITE);
    b.ring(c, c, rr * 0.8, 1, [255, 255, 230], k * 0.7);
    frames.push(b);
  }
  return frames;
}

function dustPuff() {
  const frames = [], cols = [[214, 200, 170], [178, 162, 132], [140, 126, 104]];
  const r = R(4), puffs = Array.from({ length: 7 }, (_, i) => ({
    x: 16 + (i - 3) * 3.5, vx: (i - 3) * 0.6, s: 2.5 + r() * 1.5, ph: r(),
  }));
  for (let f = 0; f < 8; f++) {
    const b = new P.Buf(32, 24), k = 1 - f / 8;
    for (const p of puffs) {
      const x = p.x + p.vx * f, y = 18 - f * 0.9 - p.ph * 2, s = p.s + f * 0.5;
      b.blob(x, y, s, cols[Math.min(2, (f / 3) | 0)], k * 0.9, 0.4);
      b.blob(x - 0.5, y - 0.5, s * 0.5, cols[0], k * 0.8);
    }
    frames.push(b);
  }
  return frames;
}

function burnLoop() {
  const frames = [], fl = new P.Flame({ height: 18, width: 7, seed: 11, bits: 0.6 });
  for (let f = 0; f < 8; f++) {
    const b = new P.Buf(32, 32);
    fl.draw(b, 16, 30, f / 8 / 0.42);           // a whole noise period over the loop
    frames.push(b);
  }
  return frames;
}

function bubbles(cols) {
  const frames = [], r = R(8), list = Array.from({ length: 5 }, (_, i) => ({
    x: 6 + i * 5 + r() * 2, t0: Math.floor(r() * 5), s: 1.2 + r(),
  }));
  for (let f = 0; f < 14; f++) {
    const b = new P.Buf(32, 40);
    for (const q of list) {
      const a = f - q.t0;
      if (a < 0 || a > 10) continue;
      const y = 36 - a * 2.8, x = q.x + Math.sin(a * 0.9) * 1.2;
      if (a > 8) sparkle(b, x, y, 1, cols[2]);
      else {
        b.ring(x, y, q.s, 1, cols[1]);
        dset(b, x - 1, y - 1, cols[2]);
      }
    }
    frames.push(b);
  }
  return frames;
}

function paraSparks() {
  const C = ramp("electric"), frames = [];
  for (let f = 0; f < 8; f++) {
    const b = new P.Buf(40, 40), r = R(f * 5 + 1);
    for (let s = 0; s < 3; s++) {
      let x = 6 + r() * 28, y = 6 + r() * 28;
      for (let i = 0; i < 4; i++) {
        const nx = x + (r() - 0.5) * 10, ny = y + (r() - 0.5) * 10;
        dline(b, x, y, nx, ny, C[2], 3, 0.6);
        dline(b, x, y, nx, ny, i % 2 ? C[4] : WHITE);
        x = nx;
        y = ny;
      }
    }
    frames.push(b);
  }
  return frames;
}

const Z_GLYPH = ["#####", "...#.", "..#..", ".#...", "#####"];
function sleepZ() {
  const frames = [], col = [220, 226, 255], sh = [90, 96, 150];
  for (let f = 0; f < 24; f++) {
    const b = new P.Buf(32, 40);
    for (let z = 0; z < 3; z++) {
      const a = f - z * 6;
      if (a < 0 || a >= 16) continue;
      const u = a / 16, s = u < 0.5 ? 1 : 2, k = u < 0.7 ? 1 : 1 - (u - 0.7) / 0.3;
      const x0 = 6 + u * 16, y0 = 32 - u * 26;
      Z_GLYPH.forEach((row, j) => [...row].forEach((ch, i) => {
        if (ch !== "#") return;
        for (let yy = 0; yy < s; yy++) for (let xx = 0; xx < s; xx++) {
          dset(b, x0 + i * s + xx + 1, y0 + j * s + yy + 1, sh, k);
          dset(b, x0 + i * s + xx, y0 + j * s + yy, col, k);
        }
      }));
    }
    frames.push(b);
  }
  return frames;
}

function confusion() {
  const frames = [], C = [[255, 236, 120], [255, 252, 210]];
  for (let f = 0; f < 8; f++) {
    const b = new P.Buf(40, 16);
    for (let i = 0; i < 3; i++) {
      const a = (f / 8) * TAU + (i * TAU) / 3, x = 20 + Math.cos(a) * 14, y = 8 + Math.sin(a) * 4;
      sparkle(b, x, y, Math.sin(a) > 0 ? 2 : 1, C[0], C[1]);
    }
    frames.push(b);
  }
  return frames;
}

function statArrows(up) {
  const frames = [], col = up ? [[120, 200, 255], [220, 244, 255]] : [[236, 110, 96], [255, 210, 200]];
  for (let f = 0; f < 12; f++) {
    const b = new P.Buf(16, 48);
    for (let i = 0; i < 3; i++) {
      const ph = ((f + i * 4) % 12) / 12, y = up ? 44 - ph * 44 : ph * 44, k = Math.sin(Math.PI * ph);
      const tip = up ? -1 : 1;
      for (let j = 0; j < 4; j++) {
        dset(b, 8 - j, y + tip * -j, col[1], k);
        dset(b, 8 + j, y + tip * -j, col[1], k);
      }
      dline(b, 8, y, 8, y - tip * 6, col[0], 2, k);
    }
    frames.push(b);
  }
  return frames;
}

function sparkleStar() {
  const frames = [];
  for (let f = 0; f < 6; f++) {
    const b = new P.Buf(11, 11), arm = f < 2 ? 4 : f < 4 ? 3 : f < 5 ? 2 : 1;
    sparkle(b, 5, 5, arm, [255, 246, 180]);
    if (f < 3) b.rect(4, 4, 7, 7, WHITE);
    frames.push(b);
  }
  return frames;
}

function healSpiral() {
  const frames = [], cols = [[120, 230, 140], [220, 255, 220]];
  for (let f = 0; f < 16; f++) {
    const b = new P.Buf(48, 64);
    for (let i = 0; i < 10; i++) {
      const ph = ((f / 16) + i / 10) % 1, a = ph * TAU * 1.5 + i, y = 60 - ph * 56;
      const x = 24 + Math.cos(a) * (14 - ph * 6), front = Math.sin(a) > 0;
      sparkle(b, x, y, front ? 2 : 1, cols[0], cols[1], Math.sin(Math.PI * ph) + 0.2);
    }
    frames.push(b);
  }
  return frames;
}

function cloud(cols) {
  // A puff that billows out from the target, drifts up and thins away:
  // overlapping blobs, a dark underside and a light crown, dither-faded.
  const frames = [], r = R(cols[0][0] + 5), puffs = Array.from({ length: 9 }, (_, i) => {
    const a = (i / 9) * TAU + r() * 0.5;
    return { a, d: 6 + r() * 5, s: 5 + r() * 3, ph: r() * TAU };
  });
  for (let f = 0; f < 16; f++) {
    const b = new P.Buf(48, 40), u = f / 15, grow = P.ease.quad(Math.min(1, f / 6));
    const k = f < 10 ? 1 : 1 - (f - 9) / 6, rise = f * 0.5;
    for (const q of puffs) {
      const x = 24 + Math.cos(q.a) * q.d * (0.4 + grow) + Math.sin(f * 0.3 + q.ph);
      const y = 24 + Math.sin(q.a) * q.d * 0.55 * (0.4 + grow) - rise;
      const rr = q.s * (0.4 + 0.6 * grow) + u * 2;
      b.blob(x, y + 1, rr, cols[0], k * 0.9, 0.3);
    }
    for (const q of puffs) {
      const x = 24 + Math.cos(q.a) * q.d * (0.4 + grow) + Math.sin(f * 0.3 + q.ph);
      const y = 24 + Math.sin(q.a) * q.d * 0.55 * (0.4 + grow) - rise;
      const rr = q.s * (0.4 + 0.6 * grow) + u * 2;
      b.blob(x - 1, y - 1.5, rr * 0.6, cols[1], k, 0.3);
    }
    frames.push(b);
  }
  return frames;
}

function iceGlint() {
  const frames = [];
  for (let f = 0; f < 8; f++) {
    const b = new P.Buf(48, 48), r = R(f + 40);
    for (let i = 0; i < 4; i++) {
      const x = 6 + r() * 36, y = 6 + r() * 36;
      sparkle(b, x, y, (f + i) % 3, [200, 240, 255]);
    }
    frames.push(b);
  }
  return frames;
}

// ── packing ──────────────────────────────────────────────────────────
function strip(frames) {
  const w = frames[0].w, h = frames[0].h, out = new P.Buf(w * frames.length, h);
  frames.forEach((fr, i) => {
    for (let y = 0; y < h; y++) out.px.set(fr.px.subarray(y * w, (y + 1) * w), y * out.w + i * w);
  });
  return out;
}

function stack(strips) {
  const W = Math.max(...strips.map((s) => s.w)), H = strips.reduce((a, s) => a + s.h, 0);
  const out = new P.Buf(W, H);
  let y0 = 0;
  const ys = [];
  for (const s of strips) {
    for (let y = 0; y < s.h; y++) out.px.set(s.px.subarray(y * s.w, (y + 1) * s.w), (y0 + y) * W);
    ys.push(y0);
    y0 += s.h;
  }
  return { buf: out, ys };
}

function main() {
  fs.mkdirSync(OUT, { recursive: true });
  const manifest = { version: 1, source: "tools/make_battle_fx.js", anims: {} };
  const files = {};
  const add = (file, name, frames, meta) => {
    (files[file] = files[file] || []).push({ name, frames, meta });
  };

  for (const t of TYPES) {
    add(`type_${t}.png`, `impact_${t}`, impactFrames(t),
      { anchor: [24, 24], rate: IMP.rate, impact: IMP.impact });
    add(`type_${t}.png`, `proj_${t}`, projectileFrames(t),
      { anchor: [16, 16], rate: PRJ.rate, loop: true });
    add(`type_${t}.png`, `charge_${t}`, chargeFrames(t), { anchor: [16, 16], rate: CHG.rate });
  }
  for (const t of ["water", "ice", "dragon", "electric"])
    for (const dir of ["up", "down"]) {
      const { frames, S, T, impact } = beamFrames(t, dir);
      add(`beam_${t}_${dir}.png`, `beam_${t}_${dir}`, frames,
        { anchor: S, to: T, rate: BEAM.rate, impact });
    }
  const C = (t) => ramp(t);
  const common = [
    ["burst_white", burstWhite(), { anchor: [24, 24], rate: 2 }],
    ["dust_puff", dustPuff(), { anchor: [16, 22], rate: 2 }],
    ["burn", burnLoop(), { anchor: [16, 30], rate: 3, loop: true }],
    ["poison_bubbles", bubbles([C("poison")[1], C("poison")[3], C("poison")[5]]), { anchor: [16, 38], rate: 2 }],
    ["para_sparks", paraSparks(), { anchor: [20, 20], rate: 3 }],
    ["sleep_z", sleepZ(), { anchor: [6, 36], rate: 2 }],
    ["confusion", confusion(), { anchor: [20, 8], rate: 3, loop: true }],
    ["stat_up", statArrows(true), { anchor: [8, 48], rate: 2 }],
    ["stat_down", statArrows(false), { anchor: [8, 48], rate: 2 }],
    ["sparkle", sparkleStar(), { anchor: [5, 5], rate: 2 }],
    ["heal", healSpiral(), { anchor: [24, 62], rate: 2 }],
    ["cloud_poison", cloud([[112, 52, 146], [190, 130, 220]]), { anchor: [24, 24], rate: 2 }],
    ["cloud_spore", cloud([[140, 160, 80], [226, 236, 170]]), { anchor: [24, 24], rate: 2 }],
    ["cloud_dark", cloud([[52, 40, 72], [120, 96, 150]]), { anchor: [24, 24], rate: 2 }],
    ["ice_glint", iceGlint(), { anchor: [24, 24], rate: 3, loop: true }],
  ];
  for (const [name, frames, meta] of common) add("common.png", name, frames, meta);

  for (const [file, items] of Object.entries(files)) {
    const strips = items.map((it) => strip(it.frames));
    const { buf, ys } = stack(strips);
    fs.writeFileSync(path.join(OUT, file), P.png(buf));
    items.forEach((it, i) => {
      manifest.anims[it.name] = {
        file, x: 0, y: ys[i], w: it.frames[0].w, h: it.frames[0].h,
        frames: it.frames.length, ...it.meta,
      };
    });
    if (PREVIEW) {
      fs.mkdirSync(PREVIEW, { recursive: true });
      for (const it of items) {
        const fr = it.frames, w = fr[0].w, h = fr[0].h;
        const bg = fr.map((f) => {
          const o = new P.Buf(w, h);
          o.clear([46, 52, 70]);
          o.sprite(f, 0, 0);
          return o;
        });
        const delay = Math.round((it.meta.rate * 1000) / 60);
        fs.writeFileSync(path.join(PREVIEW, `${it.name}.gif`), P.gif(bg, { delay, scale: 4 }));
      }
    }
  }
  fs.writeFileSync(path.join(OUT, "fx.json"), JSON.stringify(manifest, null, 1) + "\n");
  console.log(`wrote ${Object.keys(files).length} sheets, ${Object.keys(manifest.anims).length} animations to ${OUT}`);
}

main();
