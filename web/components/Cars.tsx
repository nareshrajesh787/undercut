// Original generic open-wheel car illustrations. Geometry is invented for this project and does
// not copy any real car; livery colours come from the site palette (SPEC §10.3, CLAUDE.md #5).
import { THEME } from "../lib/compound";

export interface Livery {
  body: string;
  accent: string;
}
export const LIVERIES: Livery[] = [
  { body: "#5ccfb4", accent: "#10141B" },
  { body: "#a99bf2", accent: "#ECE8DF" },
  { body: "#ff8f7a", accent: "#10141B" },
  { body: "#6fc0f2", accent: "#ECE8DF" },
  { body: "#e58fd8", accent: "#10141B" },
  { body: "#a6e07a", accent: "#10141B" },
];

/** Top view, nose along +x, centred on the origin, about 30 units long. */
export function TopCar({ livery = LIVERIES[0]!, tyre = "#ff4d8d" }: { livery?: Livery; tyre?: string }) {
  return (
    <g>
      <rect x={-15} y={-6} width={3.2} height={12} rx={0.8} fill={livery.accent} stroke="#07090d" strokeWidth={0.5} />
      <rect x={-10.5} y={-6.4} width={6} height={3} rx={1} fill={tyre} stroke="#07090d" strokeWidth={0.6} />
      <rect x={-10.5} y={3.4} width={6} height={3} rx={1} fill={tyre} stroke="#07090d" strokeWidth={0.6} />
      <rect x={4.5} y={-5.6} width={4.6} height={2.4} rx={0.8} fill={tyre} stroke="#07090d" strokeWidth={0.6} />
      <rect x={4.5} y={3.2} width={4.6} height={2.4} rx={0.8} fill={tyre} stroke="#07090d" strokeWidth={0.6} />
      <path
        d="M-12 -2.4 L-1 -3.4 L5 -1.4 L15 -0.7 L15 0.7 L5 1.4 L-1 3.4 L-12 2.4 Z"
        fill={livery.body}
        stroke="#07090d"
        strokeWidth={0.5}
      />
      <rect x={11.8} y={-5} width={2.4} height={10} rx={0.8} fill={livery.accent} stroke="#07090d" strokeWidth={0.4} />
      <ellipse cx={-1.5} cy={0} rx={2.4} ry={1.5} fill="#07090d" />
      <circle cx={-1.5} cy={0} r={1} fill={livery.accent} />
    </g>
  );
}

/** Logo mark: two stint bars, the strategist's chart, split at the stops. */
export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <rect x="2" y="7" width="12" height="7" rx="1.5" fill="#ff4d8d" />
      <rect x="16" y="7" width="14" height="7" rx="1.5" fill="#ffb020" />
      <rect x="2" y="18" width="18" height="7" rx="1.5" fill="#86b9ea" />
      <rect x="22" y="18" width="8" height="7" rx="1.5" fill={THEME.muted} />
    </svg>
  );
}
