// How the system fits together, drawn as inline SVG (SPEC §2). Two layouts: a 2 x 3 grid on wide screens
// and a single column on phones, so the text stays at a readable size in both.
const NODES = [
  { t: "Data in", a: "Session timing JSON from", b: "TracingInsights, 2022 to 2026" },
  { t: "Models", a: "Lap time (M0 to M1),", b: "pit loss, safety-car hazard" },
  { t: "Strategy", a: "Dynamic program over tyre,", b: "age and track state; simulator" },
  { t: "Forecast", a: "Filed after qualifying,", b: "before the start, never edited" },
  { t: "Score", a: "A separate job scores it", b: "after the race" },
  { t: "Site", a: "Static pages; the engine", b: "runs in a web worker" },
] as const;

const ARIA = `Data flows in six steps: ${NODES.map((n) => `${n.t}, ${n.a} ${n.b}`).join("; then ")}.`;

function Node({ x, y, w, h, i }: { x: number; y: number; w: number; h: number; i: number }) {
  const n = NODES[i]!;
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} rx="6" style={{ fill: "var(--color-panel)", stroke: "var(--color-line)" }} />
      <rect x={x} y={y} width="7" height={h} rx="3" style={{ fill: "var(--accent)" }} />
      <text x={x + 20} y={y + 28} fontSize="18" fontWeight="700" style={{ fill: "var(--color-ink)" }}>{`${i + 1}. ${n.t}`}</text>
      <text x={x + 20} y={y + 52} fontSize="14" style={{ fill: "var(--color-muted)" }}>{n.a}</text>
      <text x={x + 20} y={y + 70} fontSize="14" style={{ fill: "var(--color-muted)" }}>{n.b}</text>
    </g>
  );
}

const Defs = () => (
  <defs>
    <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0 0 L10 5 L0 10 z" style={{ fill: "var(--color-muted)" }} />
    </marker>
  </defs>
);
const link = { fill: "none", strokeWidth: 1.6, markerEnd: "url(#arr)", stroke: "var(--color-muted)" } as const;

export default function Architecture() {
  const W = 270, H = 90, GX = 50, GY = 50;
  const col = (c: number) => c * (W + GX);
  return (
    <figure>
      <svg viewBox="0 0 910 230" className="hidden w-full md:block" role="img" aria-label={ARIA}>
        <Defs />
        {[0, 1, 2].map((c) => <Node key={c} x={col(c)} y={0} w={W} h={H} i={c} />)}
        {[0, 1, 2].map((c) => <Node key={c + 3} x={col(c)} y={H + GY} w={W} h={H} i={c + 3} />)}
        <path d={`M${W} ${H / 2} H${col(1) - 4}`} style={link} />
        <path d={`M${col(1) + W} ${H / 2} H${col(2) - 4}`} style={link} />
        <path d={`M${col(2) + W / 2} ${H} V${H + GY / 2} H${W / 2} V${H + GY - 4}`} style={link} />
        <path d={`M${W} ${H + GY + H / 2} H${col(1) - 4}`} style={link} />
        <path d={`M${col(1) + W} ${H + GY + H / 2} H${col(2) - 4}`} style={link} />
      </svg>
      <svg viewBox="0 0 340 650" className="block w-full md:hidden" role="img" aria-label={ARIA}>
        <Defs />
        {NODES.map((_, i) => <Node key={i} x={10} y={i * 108} w={320} h={H} i={i} />)}
        {NODES.slice(1).map((_, i) => <path key={i} d={`M170 ${i * 108 + H} V${(i + 1) * 108 - 4}`} style={link} />)}
      </svg>
      <figcaption className="fine mt-2">
        Only data from before a race feeds a forecast for that race. Forecast files are append-only, and only the scoring job writes scores.
      </figcaption>
    </figure>
  );
}
