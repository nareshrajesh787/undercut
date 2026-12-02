"use client";
// Night race under floodlights: an invented circuit drawn on canvas, with the real race on it.
// Tyre compounds, pit laps and safety-car periods come from the exported race. Where the dots sit
// along the lap is illustrative (the export holds no gaps). No photos, no real circuit shapes.
import { useEffect, useRef } from "react";
import { useScene, type SceneState } from "./SceneContext";
import { PIT_D, TRACK_D } from "../Track";
import { colorOf } from "../../lib/compound";
import { useReducedMotion } from "../../lib/motion";
import { clamp, lerp, mod1, pitBlend, pitsOnLap, stintAt, trainPhase } from "../../lib/scene";
import type { RaceData } from "../../lib/types";

const VB = { x0: 30, y0: 28, w: 410, h: 244 };
const NS = "http://www.w3.org/2000/svg";

interface Pt { x: number; y: number }
interface Geo { track: Pt[]; trackLen: number; pit: Pt[] }

function buildGeo(nDrivers: number): Geo {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("style", "position:absolute;width:0;height:0;visibility:hidden");
  const tp = document.createElementNS(NS, "path");
  tp.setAttribute("d", TRACK_D);
  const pp = document.createElementNS(NS, "path");
  pp.setAttribute("d", PIT_D);
  svg.append(tp, pp);
  document.body.appendChild(svg);
  const len = tp.getTotalLength();
  const plen = pp.getTotalLength();
  const N = 900;
  const track = Array.from({ length: N + 1 }, (_, i) => {
    const p = tp.getPointAtLength((i / N) * len);
    return { x: p.x, y: p.y };
  });
  const pit = Array.from({ length: nDrivers }, (_, i) => {
    const p = pp.getPointAtLength(plen * (0.12 + 0.76 * (i / Math.max(1, nDrivers - 1))));
    return { x: p.x, y: p.y - (i % 2 === 0 ? 0 : 5) };
  });
  svg.remove();
  return { track, trackLen: len, pit };
}

function onTrack(g: Geo, f: number, perp = 0): Pt & { a: number } {
  const u = mod1(f) * (g.track.length - 1);
  const i = Math.floor(u);
  const a = g.track[i]!;
  const b = g.track[Math.min(i + 1, g.track.length - 1)]!;
  const t = u - i;
  const x = lerp(a.x, b.x, t);
  const y = lerp(a.y, b.y, t);
  const dx = b.x - a.x || 1e-6;
  const dy = b.y - a.y;
  const d = Math.hypot(dx, dy) || 1;
  return { x: x - (dy / d) * perp, y: y + (dx / d) * perp, a: Math.atan2(dy, dx) };
}

function layout(W: number, H: number) {
  const wide = W >= 1024;
  const rx = wide ? W * 0.45 : W * 0.04;
  const ry = wide ? H * 0.06 : H * 0.08;
  const rw = wide ? W * 0.53 : W * 0.92;
  const rh = wide ? H * 0.55 : H * 0.84;
  const s = Math.min(rw / VB.w, rh / VB.h);
  return { s, ox: rx + (rw - VB.w * s) / 2 - VB.x0 * s, oy: ry + (rh - VB.h * s) / 2 - VB.y0 * s };
}

function noiseTile(): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = c.height = 160;
  const x = c.getContext("2d")!;
  const img = x.createImageData(160, 160);
  let seed = 2026;
  for (let i = 0; i < img.data.length; i += 4) {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    const v = 120 + ((seed >>> 24) & 127);
    img.data[i] = img.data[i + 1] = img.data[i + 2] = v;
    img.data[i + 3] = 12;
  }
  x.putImageData(img, 0, 0);
  return c;
}

function makeLayer(W: number, H: number, dpr: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement("canvas");
  c.width = Math.round(W * dpr);
  c.height = Math.round(H * dpr);
  const x = c.getContext("2d")!;
  x.scale(dpr, dpr);
  return [c, x];
}

function strokeTrack(x: CanvasRenderingContext2D, lw: number, color: string, dash: number[] = [], extra?: () => void) {
  x.lineWidth = lw;
  x.strokeStyle = color;
  x.setLineDash(dash);
  extra?.();
  x.stroke(new Path2D(TRACK_D));
}

function buildStatic(W: number, H: number, dpr: number, g: Geo): HTMLCanvasElement {
  const [c, x] = makeLayer(W, H, dpr);
  const { s, ox, oy } = layout(W, H);
  const cx = ox + 235 * s;
  const cy = oy + 150 * s;
  const bg = x.createRadialGradient(cx, cy, 0, cx, cy, Math.max(W, H) * 0.85);
  bg.addColorStop(0, "#1b2535");
  bg.addColorStop(0.5, "#101620");
  bg.addColorStop(1, "#070a0f");
  x.fillStyle = bg;
  x.fillRect(0, 0, W, H);

  // Timing grid: faint, slightly rotated.
  x.save();
  x.translate(cx, cy);
  x.rotate(-0.14);
  x.strokeStyle = "rgba(150,185,230,0.05)";
  x.lineWidth = 1;
  const step = 64;
  for (let i = -30; i <= 30; i++) {
    x.beginPath(); x.moveTo(i * step, -H * 1.5); x.lineTo(i * step, H * 1.5); x.stroke();
    x.beginPath(); x.moveTo(-W * 1.5, i * step); x.lineTo(W * 1.5, i * step); x.stroke();
  }
  x.restore();

  // Floodlight pools.
  x.save();
  x.globalCompositeOperation = "screen";
  const towers: [number, number, number][] = [[70, 48, 150], [410, 48, 130], [425, 225, 140], [60, 228, 150], [235, 140, 170]];
  for (const [tx, ty, r] of towers) {
    const px = ox + tx * s;
    const py = oy + ty * s;
    const rr = r * s;
    const gr = x.createRadialGradient(px, py, 0, px, py, rr);
    gr.addColorStop(0, "rgba(170,205,255,0.17)");
    gr.addColorStop(0.45, "rgba(120,160,230,0.05)");
    gr.addColorStop(1, "rgba(120,160,230,0)");
    x.fillStyle = gr;
    x.fillRect(px - rr, py - rr, rr * 2, rr * 2);
  }
  x.restore();

  // Circuit.
  x.save();
  x.translate(ox, oy);
  x.scale(s, s);
  x.lineJoin = "round";
  x.lineCap = "butt";
  strokeTrack(x, 44, "rgba(110,160,255,0.045)");
  strokeTrack(x, 33, "rgba(110,160,255,0.06)");
  strokeTrack(x, 27, "#0e131b");
  strokeTrack(x, 22, "rgba(247,245,240,0.5)");
  strokeTrack(x, 22, "rgba(200,35,59,0.8)", [9, 9]);
  strokeTrack(x, 17, "#1f2733");
  strokeTrack(x, 17, "rgba(255,255,255,0.025)");
  strokeTrack(x, 0.9, "rgba(255,255,255,0.15)", [6, 9]);
  const third = g.trackLen / 3;
  const sectors = ["#5ccfb4", "#a99bf2", "#6fc0f2"];
  sectors.forEach((col, i) => {
    strokeTrack(x, 2.4, col, [third - 7, g.trackLen * 2], () => {
      x.lineDashOffset = -(i * third + 3);
      x.shadowColor = col;
      x.shadowBlur = 12 * dpr;
    });
    x.shadowBlur = 0;
  });
  x.setLineDash([]);
  x.lineDashOffset = 0;
  x.lineCap = "round";
  x.strokeStyle = "#1b222c"; x.lineWidth = 5;
  x.stroke(new Path2D("M 120 256 L 140 238 M 300 256 L 280 238"));
  x.strokeStyle = "#171d26"; x.lineWidth = 14;
  x.stroke(new Path2D(PIT_D));
  x.strokeStyle = "rgba(255,255,255,0.12)"; x.lineWidth = 0.8; x.setLineDash([4, 6]);
  x.stroke(new Path2D(PIT_D));
  x.setLineDash([3, 3]);
  x.strokeStyle = "#f7f5f0"; x.lineWidth = 3; x.lineCap = "butt";
  x.stroke(new Path2D("M210 226 V244"));
  x.restore();

  // Fine grain, then the vignette that keeps text readable at the edges.
  x.save();
  x.fillStyle = x.createPattern(noiseTile(), "repeat")!;
  x.globalAlpha = 0.9;
  x.fillRect(0, 0, W, H);
  x.restore();
  const vg = x.createRadialGradient(cx, cy, Math.min(W, H) * 0.3, cx, cy, Math.max(W, H) * 0.78);
  vg.addColorStop(0, "rgba(4,6,10,0)");
  vg.addColorStop(1, "rgba(4,6,10,0.78)");
  x.fillStyle = vg;
  x.fillRect(0, 0, W, H);
  return c;
}

function buildAmber(W: number, H: number, dpr: number): HTMLCanvasElement {
  const [c, x] = makeLayer(W, H, dpr);
  const { s, ox, oy } = layout(W, H);
  const gr = x.createRadialGradient(ox + 235 * s, oy + 120 * s, 0, ox + 235 * s, oy + 120 * s, Math.max(W, H) * 0.6);
  gr.addColorStop(0, "rgba(242,185,29,0.20)");
  gr.addColorStop(1, "rgba(242,185,29,0)");
  x.fillStyle = gr;
  x.fillRect(0, 0, W, H);
  x.save();
  x.translate(ox, oy);
  x.scale(s, s);
  x.lineJoin = "round";
  x.shadowColor = "#f2b91d";
  x.shadowBlur = 26 * dpr;
  strokeTrack(x, 21, "rgba(242,185,29,0.42)");
  x.restore();
  return c;
}

const sprites = new Map<string, HTMLCanvasElement>();
function glow(color: string): HTMLCanvasElement {
  let c = sprites.get(color);
  if (!c) {
    c = document.createElement("canvas");
    c.width = c.height = 64;
    const x = c.getContext("2d")!;
    const g = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0, color);
    g.addColorStop(0.25, color + "99");
    g.addColorStop(1, color + "00");
    x.fillStyle = g;
    x.fillRect(0, 0, 64, 64);
    sprites.set(color, c);
  }
  return c;
}

export default function NightTrack({ race }: { race: RaceData }) {
  const store = useScene();
  const reduced = useReducedMotion();
  const wrap = useRef<HTMLDivElement>(null);
  const cv = useRef<HTMLCanvasElement>(null);
  const redrawRef = useRef<() => void>(() => {});

  useEffect(() => {
    const canvas = cv.current;
    const box = wrap.current;
    if (!canvas || !box) return;
    const ctx = canvas.getContext("2d")!;
    const geo = buildGeo(race.drivers.length);
    const drivers = race.drivers;
    let W = 0, H = 0, dpr = 1;
    let staticC: HTMLCanvasElement | null = null;
    let amberC: HTMLCanvasElement | null = null;
    const trails: Pt[][] = drivers.map(() => []);
    const cur = { dim: 0, arcs: 0, settle: 0, sc: 0 };
    const pulses: number[] = [];
    let lastPulse = store.state.pulse;
    let time = reduced ? 4 : 0;
    let last = performance.now();
    let raf = 0;
    let visible = true;

    const size = () => {
      const r = box.getBoundingClientRect();
      W = Math.max(1, Math.round(r.width));
      H = Math.max(1, Math.round(r.height));
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(W * dpr);
      canvas.height = Math.round(H * dpr);
      staticC = buildStatic(W, H, dpr, geo);
      amberC = buildAmber(W, H, dpr);
      trails.forEach((t) => (t.length = 0));
      draw(0);
    };

    function targets(st: SceneState) {
      return { dim: st.mode === "undercut" ? 1 : 0, arcs: st.mode === "wear" ? 1 : 0, settle: st.mode === "evidence" ? 1 : 0, sc: st.sc };
    }

    function draw(dt: number) {
      if (!staticC || !amberC) return;
      const st = store.state;
      const tg = targets(st);
      const k = reduced ? 1 : 1 - Math.exp(-dt * 3.2);
      cur.dim += (tg.dim - cur.dim) * k;
      cur.arcs += (tg.arcs - cur.arcs) * k;
      cur.settle += (tg.settle - cur.settle) * k;
      cur.sc += (tg.sc - cur.sc) * k;
      if (!reduced) time += dt;
      if (st.pulse !== lastPulse) { lastPulse = st.pulse; if (!reduced) pulses.push(time); }

      const { s, ox, oy } = layout(W, H);
      const px = (p: Pt): Pt => ({ x: ox + p.x * s, y: oy + p.y * s });
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.drawImage(staticC, 0, 0, W, H);
      if (cur.sc > 0.01) { ctx.globalAlpha = cur.sc; ctx.drawImage(amberC, 0, 0, W, H); ctx.globalAlpha = 1; }

      const L = Math.floor(st.lap);
      const frac = st.lap - L;
      const spacing = lerp(1, 0.38, cur.sc);
      const hl = st.hl;
      const small = W < 1024 ? 0.8 : 1;

      // Gap bar along the road between the two spotlight cars.
      if (hl && cur.dim > 0.02) {
        const start = mod1(hl.chase) * geo.trackLen;
        const seg = mod1(hl.lead - hl.chase) * geo.trackLen;
        ctx.save();
        ctx.translate(ox, oy); ctx.scale(s, s);
        ctx.lineCap = "butt"; ctx.lineWidth = 17; ctx.globalAlpha = cur.dim;
        ctx.strokeStyle = "rgba(236,232,223,0.55)";
        const tp = new Path2D(TRACK_D);
        const over = start + seg - geo.trackLen;
        ctx.setLineDash([Math.min(seg, geo.trackLen - start), geo.trackLen * 2]); ctx.lineDashOffset = -start; ctx.stroke(tp);
        if (over > 0) { ctx.setLineDash([over, geo.trackLen * 2]); ctx.lineDashOffset = 0; ctx.stroke(tp); }
        ctx.restore();
      }

      // Field.
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      drivers.forEach((d, i) => {
        const stint = stintAt(d.stints, L);
        if (!stint) return;
        const col = colorOf(stint.compound);
        const base = onTrack(geo, trainPhase(i, time, spacing), i % 2 === 0 ? -2.6 : 2.6);
        const pit = pitBlend(frac, pitsOnLap(d.stints, L), pitsOnLap(d.stints, L - 1));
        const pp = geo.pit[i]!;
        let X = lerp(base.x, pp.x, pit);
        let Y = lerp(base.y, pp.y, pit);
        if (cur.settle > 0.001) {
          const gp = onTrack(geo, 1 - 0.012 - i * 0.0098, i % 2 === 0 ? -3.2 : 3.2);
          X = lerp(X, gp.x, cur.settle);
          Y = lerp(Y, gp.y, cur.settle);
        }
        const p = px({ x: X, y: Y });
        const alpha = lerp(1, 0.16, cur.dim);
        const tr = trails[i]!;
        if (!reduced) {
          const lastP = tr[tr.length - 1];
          if (!lastP || Math.hypot(lastP.x - p.x, lastP.y - p.y) > 0.6) tr.push(p);
          if (tr.length > 16) tr.shift();
          if (pit < 0.5 && cur.settle < 0.5) {
            for (let j = 1; j < tr.length; j++) {
              const a = tr[j - 1]!, b = tr[j]!;
              if (Math.hypot(a.x - b.x, a.y - b.y) > 30) continue;
              const u = j / tr.length;
              ctx.strokeStyle = col;
              ctx.globalAlpha = 0.42 * u * alpha * (1 - cur.settle);
              ctx.lineWidth = (0.8 + 2.4 * u) * small;
              ctx.lineCap = "round";
              ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
            }
          }
        }
        ctx.globalAlpha = alpha;
        const r = 15 * small;
        ctx.drawImage(glow(col), p.x - r, p.y - r, r * 2, r * 2);
        ctx.globalAlpha = Math.min(1, alpha * 1.2);
        ctx.fillStyle = col;
        ctx.beginPath(); ctx.arc(p.x, p.y, 2.7 * small, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#fff";
        ctx.globalAlpha = 0.85 * alpha;
        ctx.beginPath(); ctx.arc(p.x, p.y, 1.1 * small, 0, Math.PI * 2); ctx.fill();
        if (cur.arcs > 0.02) {
          const age = L - stint.start_lap + 1;
          ctx.globalAlpha = 0.9 * cur.arcs;
          ctx.strokeStyle = "#ece8df"; ctx.lineWidth = 1.6; ctx.lineCap = "round";
          ctx.beginPath();
          ctx.arc(p.x, p.y, 7.5 * small, -Math.PI / 2, -Math.PI / 2 + clamp(age / 38) * Math.PI * 2);
          ctx.stroke();
        }
      });
      ctx.restore();

      // Safety car at the head of the bunched field.
      if (cur.sc > 0.02) {
        const q = px(onTrack(geo, trainPhase(-2.5, time, spacing)));
        ctx.save();
        ctx.globalAlpha = cur.sc;
        ctx.drawImage(glow("#f2b91d"), q.x - 20, q.y - 20, 40, 40);
        ctx.fillStyle = "#f2b91d";
        ctx.beginPath(); ctx.arc(q.x, q.y, 4.2, 0, Math.PI * 2); ctx.fill();
        ctx.font = "600 11px 'IBM Plex Sans', sans-serif";
        ctx.fillStyle = "#f2b91d";
        ctx.fillText("Safety car", q.x + 10, q.y - 8);
        ctx.restore();
      }

      // Spotlight cars for the undercut.
      if (hl && cur.dim > 0.02) {
        const place = (f: number, inPit: boolean) => {
          const t = onTrack(geo, f);
          return px(inPit ? { x: t.x, y: 256 } : t);
        };
        const pairs: [string, string, Pt][] = [
          ["Rival", hl.leadColor, place(hl.lead, false)],
          ["Chaser", hl.chaseColor, place(hl.chase, hl.chaseInPit)],
        ];
        ctx.save();
        ctx.globalAlpha = cur.dim;
        for (const [name, col, p] of pairs) {
          ctx.drawImage(glow(col), p.x - 26, p.y - 26, 52, 52);
          ctx.fillStyle = col;
          ctx.beginPath(); ctx.arc(p.x, p.y, 5.2 * small, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = "#ece8df"; ctx.lineWidth = 1.5;
          ctx.beginPath(); ctx.arc(p.x, p.y, 8.5 * small, 0, Math.PI * 2); ctx.stroke();
          ctx.font = "600 12px 'IBM Plex Sans', sans-serif";
          ctx.fillStyle = "#ece8df";
          ctx.fillText(name, name === "Rival" ? p.x + 12 : p.x - 12 - ctx.measureText(name).width, name === "Rival" ? p.y - 11 : p.y + 20);
        }
        const mid = place(mod1(hl.chase + mod1(hl.lead - hl.chase) / 2), false);
        ctx.font = "600 12px 'IBM Plex Sans', sans-serif";
        ctx.fillStyle = "#ece8df";
        ctx.fillText(hl.gapLabel, mid.x - 10, mid.y - 22);
        ctx.restore();
      }

      // Evidence pulses on the start line.
      for (let i = pulses.length - 1; i >= 0; i--) {
        const age = time - pulses[i]!;
        if (age > 1.3) { pulses.splice(i, 1); continue; }
        const q = px({ x: 210, y: 235 });
        ctx.save();
        ctx.globalAlpha = (1 - age / 1.3) * 0.7;
        ctx.strokeStyle = "#5ccfb4"; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(q.x, q.y, 10 + age * 60 * s, 0, Math.PI * 2); ctx.stroke();
        ctx.restore();
      }
    }
    redrawRef.current = () => draw(0.016);

    const loop = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (visible && !document.hidden) draw(dt);
      raf = requestAnimationFrame(loop);
    };

    const ro = new ResizeObserver(size);
    ro.observe(box);
    const io = new IntersectionObserver(([e]) => { visible = e?.isIntersecting ?? true; }, { rootMargin: "100px" });
    io.observe(box);
    const unsub = store.subscribe(() => { if (reduced) draw(0.016); });
    size();
    if (!reduced) raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      unsub();
    };
  }, [race, reduced, store]);

  return (
    <div ref={wrap} className="absolute inset-0" aria-hidden="true">
      <canvas ref={cv} className="block h-full w-full" />
    </div>
  );
}
