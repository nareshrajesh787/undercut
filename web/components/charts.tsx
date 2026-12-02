import { colorOf, letterOf } from "../lib/compound";
import type { DriverReplay, Neutralization, WearPoint } from "../lib/types";

const INK = "#ECE8DF";
const MUTED = "#A6A59D";
const GRID = "#323A47";

/** Wear slope belief (mean +/- sd, s per lap) for one compound over the laps seen so far. */
export function WearChart({
  wear,
  compound,
  lap,
}: {
  wear: WearPoint[];
  compound: string;
  lap: number;
}) {
  const W = 320;
  const H = 150;
  const m = { l: 44, r: 8, t: 8, b: 24 };
  const pts = wear.map((w) => ({ lap: w.lap, mean: w.beta[compound]?.[0] ?? 0, sd: w.beta[compound]?.[1] ?? 0 }));
  if (pts.length === 0) return null;
  const lo = Math.min(...pts.map((p) => p.mean - p.sd));
  const hi = Math.max(...pts.map((p) => p.mean + p.sd));
  const first = pts[0]!.lap;
  const last = pts[pts.length - 1]!.lap;
  const x = (l: number) => m.l + ((l - first) / Math.max(last - first, 1)) * (W - m.l - m.r);
  const y = (v: number) => H - m.b - ((v - lo) / Math.max(hi - lo, 1e-9)) * (H - m.t - m.b);
  const upto = pts.filter((p) => p.lap <= lap);
  const band = (arr: typeof pts) =>
    arr.map((p) => `${x(p.lap)},${y(p.mean + p.sd)}`).join(" ") +
    " " +
    [...arr].reverse().map((p) => `${x(p.lap)},${y(p.mean - p.sd)}`).join(" ");
  const cur = pts.find((p) => p.lap === lap) ?? upto[upto.length - 1];
  const color = colorOf(compound);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full"
      aria-label={`${compound} wear slope belief, mean plus or minus one standard deviation, laps ${first} to ${last}`}>
      <rect x={0} y={0} width={W} height={H} fill="#0B0F15" />
      <line x1={m.l} x2={W - m.r} y1={y(0)} y2={y(0)} stroke={GRID} strokeDasharray="3 3" />
      <polygon points={band(pts)} fill={color} opacity={0.12} />
      {upto.length > 1 && <polygon points={band(upto)} fill={color} opacity={0.3} />}
      <polyline points={pts.map((p) => `${x(p.lap)},${y(p.mean)}`).join(" ")} fill="none" stroke={color} strokeWidth={1} opacity={0.4} />
      {upto.length > 1 && (
        <polyline points={upto.map((p) => `${x(p.lap)},${y(p.mean)}`).join(" ")} fill="none" stroke={color} strokeWidth={2} />
      )}
      <line x1={x(lap)} x2={x(lap)} y1={m.t} y2={H - m.b} stroke={INK} strokeWidth={1} />
      {cur && <circle cx={x(cur.lap)} cy={y(cur.mean)} r={3.5} fill={color} stroke="#0B0F15" />}
      <text x={m.l - 4} y={y(hi) + 8} textAnchor="end" fontSize={10} fill={MUTED}>{hi.toFixed(2)}</text>
      <text x={m.l - 4} y={y(lo)} textAnchor="end" fontSize={10} fill={MUTED}>{lo.toFixed(2)}</text>
      <text x={m.l} y={H - 8} fontSize={10} fill={MUTED}>lap {first}</text>
      <text x={W - m.r} y={H - 8} textAnchor="end" fontSize={10} fill={MUTED}>lap {last}</text>
    </svg>
  );
}

/** Actual stints, neutralizations, green-flag pit window and SC reaction markers for one driver. */
export function StintChart({
  driver,
  neutralizations,
  totalLaps,
  lap,
}: {
  driver: DriverReplay;
  neutralizations: Neutralization[];
  totalLaps: number;
  lap: number;
}) {
  const W = 400;
  const H = 150;
  const m = { l: 74, r: 6, t: 16, b: 22 };
  const x = (l: number) => m.l + ((l - 1) / totalLaps) * (W - m.l - m.r);
  const lw = (W - m.l - m.r) / totalLaps;
  const lanes = { stint: 24, window: 62, sc: 96 };
  const green = driver.advice.filter((a) => a.green !== "stay");
  const sc = driver.advice.filter((a) => a.sc !== "stay");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full"
      aria-label={`Stints for ${driver.driver}, neutralizations, green-flag pit window and safety-car reaction laps`}>
      <rect x={0} y={0} width={W} height={H} fill="#0B0F15" />
      {neutralizations.map((n, i) => (
        <g key={i}>
          <rect x={x(n.start_lap)} y={m.t - 4} width={(n.end_lap - n.start_lap + 1) * lw} height={H - m.t - m.b + 4} fill="#F2B91D" fillOpacity={0.2} />
          <text x={x(n.start_lap) + 2} y={m.t - 6} fontSize={10} fill={MUTED}>{n.type}</text>
        </g>
      ))}
      <text x={4} y={lanes.stint + 15} fontSize={11} fill={INK}>Stints</text>
      <text x={4} y={lanes.window + 15} fontSize={11} fill={INK}>Pit window</text>
      <text x={4} y={lanes.sc + 15} fontSize={11} fill={INK}>SC reaction</text>
      {driver.stints.map((s, i) => (
        <g key={i}>
          <rect x={x(s.start_lap)} y={lanes.stint} width={(s.end_lap - s.start_lap + 1) * lw} height={22} fill={colorOf(s.compound)} />
          {(s.end_lap - s.start_lap + 1) * lw > 12 && (
            <text x={x(s.start_lap) + 4} y={lanes.stint + 15} fontSize={11} fill="#10141B" fontWeight={800}>{letterOf(s.compound)}</text>
          )}
        </g>
      ))}
      {green.map((a) => (
        <rect key={a.lap} x={x(a.lap + 1)} y={lanes.window} width={lw} height={22} fill={colorOf(a.green)} opacity={0.55} />
      ))}
      {sc.map((a) => (
        <rect key={a.lap} x={x(a.lap + 1) + lw * 0.1} y={lanes.sc + 3} width={Math.max(lw * 0.8, 2)} height={16} fill={colorOf(a.sc)} />
      ))}
      <line x1={x(lap + 1)} x2={x(lap + 1)} y1={m.t - 4} y2={H - m.b} stroke={INK} strokeWidth={1.5} />
      <text x={m.l} y={H - 6} fontSize={10} fill={MUTED}>lap 1</text>
      <text x={W - m.r} y={H - 6} textAnchor="end" fontSize={10} fill={MUTED}>lap {totalLaps}</text>
    </svg>
  );
}
