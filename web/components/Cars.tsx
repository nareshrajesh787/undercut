// Original generic open-wheel car illustrations. Geometry is invented for this project and does
// not copy any real car; livery colours come from the site palette (SPEC §10.3, CLAUDE.md #5).
import { THEME } from "../lib/compound";

export interface Livery {
  body: string;
  accent: string;
}
export const LIVERIES: Livery[] = [
  { body: "#b8f23a", accent: "#0a0e1c" },
  { body: "#ff3d7f", accent: "#f4f6fb" },
  { body: "#7be0d4", accent: "#0a0e1c" },
  { body: "#f4f6fb", accent: "#ff3d7f" },
];

/** Side view, nose to the right. viewBox 0 0 320 100. */
export function SideCar({
  livery = LIVERIES[0]!,
  tyre = "#ff4d8d",
  spinning = false,
  className,
}: {
  livery?: Livery;
  tyre?: string;
  spinning?: boolean;
  className?: string;
}) {
  const wheel = (cx: number, cy: number, r: number) => (
    <g>
      <circle cx={cx} cy={cy} r={r} fill="#05070f" />
      <circle cx={cx} cy={cy} r={r * 0.82} fill="none" stroke={tyre} strokeWidth={r * 0.14} />
      <g className={spinning ? "wheel-spin" : undefined}>
        <circle cx={cx} cy={cy} r={r * 0.5} fill="#2a3668" />
        <path d={`M${cx} ${cy - r * 0.5} V${cy + r * 0.5} M${cx - r * 0.5} ${cy} H${cx + r * 0.5}`} stroke="#8a97c4" strokeWidth={2} />
        <circle cx={cx} cy={cy} r={r * 0.14} fill="#eef2fb" />
      </g>
    </g>
  );
  return (
    <svg viewBox="0 0 320 100" className={className} role="img" aria-label="Illustration of a generic open-wheel race car">
      {/* ground shadow */}
      <ellipse cx={160} cy={90} rx={140} ry={5} fill="#000" opacity={0.35} />
      {/* rear wing */}
      <rect x={22} y={20} width={50} height={6} rx={2} fill={livery.accent} />
      <rect x={22} y={32} width={46} height={4} rx={2} fill={livery.body} />
      <path d="M20 14 H28 V52 H20 Z" fill={livery.body} />
      <rect x={44} y={26} width={4} height={30} fill="#1c2550" />
      {/* floor and diffuser */}
      <path d="M52 72 L96 76 L250 76 L282 70 L284 74 L250 82 L96 82 L52 78 Z" fill="#0a0e1c" />
      {/* body */}
      <path
        d="M54 58 L58 44 L96 40 L118 30 L150 32 L176 44 L246 50 L296 66 L296 72 L250 74 L98 74 L58 72 Z"
        fill={livery.body}
      />
      {/* side pod stripe */}
      <path d="M96 56 L180 56 L240 62 L240 66 L180 62 L96 62 Z" fill={livery.accent} />
      {/* engine cover fin */}
      <path d="M62 44 L112 34 L120 32 L116 42 L66 50 Z" fill={livery.accent} opacity={0.9} />
      {/* cockpit, helmet and roll hoop */}
      <path d="M142 46 Q158 28 188 46 Z" fill="#0a0e1c" />
      <circle cx={162} cy={40} r={8} fill={livery.accent} />
      <path d="M150 48 Q154 24 176 28" fill="none" stroke="#eef2fb" strokeWidth={3} strokeLinecap="round" />
      {/* nose and front wing */}
      <path d="M262 58 L308 70 L306 76 L262 70 Z" fill={livery.body} />
      <rect x={262} y={80} width={52} height={4} rx={2} fill={livery.accent} />
      <rect x={300} y={70} width={5} height={18} rx={2} fill={livery.body} />
      <path d="M232 70 L236 82" stroke="#8a97c4" strokeWidth={3} />
      {wheel(80, 66, 21)}
      {wheel(236, 70, 17)}
    </svg>
  );
}

/** Top view, nose along +x, centred on the origin, about 30 units long. */
export function TopCar({ livery = LIVERIES[0]!, tyre = "#ff4d8d" }: { livery?: Livery; tyre?: string }) {
  return (
    <g>
      <rect x={-15} y={-6} width={3.2} height={12} rx={0.8} fill={livery.accent} stroke="#05070f" strokeWidth={0.5} />
      <rect x={-10.5} y={-6.4} width={6} height={3} rx={1} fill={tyre} stroke="#05070f" strokeWidth={0.6} />
      <rect x={-10.5} y={3.4} width={6} height={3} rx={1} fill={tyre} stroke="#05070f" strokeWidth={0.6} />
      <rect x={4.5} y={-5.6} width={4.6} height={2.4} rx={0.8} fill={tyre} stroke="#05070f" strokeWidth={0.6} />
      <rect x={4.5} y={3.2} width={4.6} height={2.4} rx={0.8} fill={tyre} stroke="#05070f" strokeWidth={0.6} />
      <path
        d="M-12 -2.4 L-1 -3.4 L5 -1.4 L15 -0.7 L15 0.7 L5 1.4 L-1 3.4 L-12 2.4 Z"
        fill={livery.body}
        stroke="#05070f"
        strokeWidth={0.5}
      />
      <rect x={11.8} y={-5} width={2.4} height={10} rx={0.8} fill={livery.accent} stroke="#05070f" strokeWidth={0.4} />
      <ellipse cx={-1.5} cy={0} rx={2.4} ry={1.5} fill="#05070f" />
      <circle cx={-1.5} cy={0} r={1} fill={livery.accent} />
    </g>
  );
}

/** Logo mark: a wedge nose cutting under a bar, as in an undercut. */
export function LogoMark({ size = 30 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <rect width={32} height={32} rx={8} fill={THEME.raise} />
      <path d="M4 12 H20 L28 19 H4 Z" fill={THEME.lime} />
      <path d="M4 22 H22 L25 24.5 H4 Z" fill={THEME.hot} />
      <circle cx={10} cy={20} r={2.6} fill="#05070f" />
      <circle cx={22} cy={20} r={2.6} fill="#05070f" />
    </svg>
  );
}
