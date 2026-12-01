// Port of src/undercut/strategy/dp.py (SPEC §7.1). Same operation order as the numpy code so
// floating-point results and tie-breaking (first minimum wins, strict `<` to pit) agree.
import { STAY, TrackState, stateIndex } from "./types";
import type { DPProblem, DPSolution, HazardSpec, Stop } from "./types";

export const MAX_FAMILY_STOPS = 3;

/** 3x3 row-stochastic matrix from lap j to j + 1 (uses entry[j]). */
export function transitionMatrix(h: HazardSpec, j: number): number[][] {
  const sc = h.sc_entry[j] as number;
  const vsc = h.vsc_entry[j] as number;
  return [
    [Math.max(0, 1 - sc - vsc), sc, vsc],
    [h.sc_exit, 1 - h.sc_exit, 0],
    [h.vsc_exit, 0, 1 - h.vsc_exit],
  ];
}

export function initialDistribution(h: HazardSpec): number[] {
  const sc = h.sc_entry[0] as number;
  const vsc = h.vsc_entry[0] as number;
  return [Math.max(0, 1 - sc - vsc), sc, vsc];
}

/** Marginal track-state distribution per lap, shape (N, 3). */
export function marginals(p: DPProblem): number[][] {
  const pi: number[][] = [initialDistribution(p.hazard)];
  for (let j = 1; j < p.total_laps; j++) {
    const prev = pi[j - 1] as number[];
    const t = transitionMatrix(p.hazard, j);
    const row = [0, 0, 0];
    for (let s2 = 0; s2 < 3; s2++) {
      let acc = 0;
      for (let s = 0; s < 3; s++) acc += (prev[s] as number) * ((t[s] as number[])[s2] as number);
      row[s2] = acc;
    }
    pi.push(row);
  }
  return pi;
}

/** out[..., s] = sum_s' P[s][s'] v[..., s'], skipping zero-probability terms (no 0 * inf). */
function expect(v: Float64Array, P: number[][]): Float64Array {
  const out = new Float64Array(v.length);
  for (let base = 0; base < v.length; base += 3) {
    for (let s = 0; s < 3; s++) {
      const row = P[s] as number[];
      let acc = 0;
      for (let s2 = 0; s2 < 3; s2++) {
        const q = row[s2] as number;
        if (q > 0) acc += q * (v[base + s2] as number);
      }
      out[base + s] = acc;
    }
  }
  return out;
}

function popcount(x: number): number {
  let n = 0;
  for (let v = x; v > 0; v >>= 1) n += v & 1;
  return n;
}

interface Tables {
  n: number;
  cn: number;
  A: number; // a_max
  mn: number;
  lt: Float64Array; // (C, a_max, N)
  termOk: boolean[];
  newmask: number[][]; // [k][m]
}

function ltAt(t: Tables, c: number, a: number, i: number): number {
  return t.lt[(c * t.A + a) * t.n + i] as number;
}

/** Best open-loop time-to-go from lap 1 at (layer, c, a, m); see dp.py `_open_loop`. */
function openLoop(
  t: Tables,
  pitC: number[],
  slowC: number[],
  nStops: number | null,
): Float64Array {
  const { n, cn, A, mn } = t;
  const layers = nStops === null ? 1 : nStops + 1;
  const a1 = A + 1;
  const size = cn * a1 * mn;
  let w = new Float64Array(layers * size).fill(Infinity);
  for (let c = 0; c < cn; c++)
    for (let a = 0; a < a1; a++)
      for (let m = 0; m < mn; m++) w[(c * a1 + a) * mn + m] = t.termOk[m] ? 0 : Infinity; // layer 0 only: only r == 0 may end the race
  const at = (L: number, c: number, a: number, m: number) => L * size + (c * a1 + a) * mn + m;
  for (let i = n - 1; i >= 0; i--) {
    const stay = new Float64Array(layers * size).fill(Infinity);
    for (let L = 0; L < layers; L++)
      for (let c = 0; c < cn; c++)
        for (let a = 0; a < A; a++) {
          const lap = ltAt(t, c, a, i) + (slowC[i] as number);
          for (let m = 0; m < mn; m++)
            stay[at(L, c, a, m)] = lap + (w[at(L, c, a + 1, m)] as number);
        }
    if (i < 1) {
      w = stay;
      continue;
    }
    const base: number[] = [];
    for (let c = 0; c < cn; c++)
      base.push((pitC[i] as number) + (slowC[i] as number) + ltAt(t, c, 0, i));
    const pitFor = (srcLayer: number): Float64Array => {
      const pit = new Float64Array(mn).fill(Infinity);
      for (let m = 0; m < mn; m++)
        for (let k = 0; k < cn; k++) {
          const v = (base[k] as number) + (w[at(srcLayer, k, 1, (t.newmask[k] as number[])[m] as number)] as number);
          if (v < (pit[m] as number)) pit[m] = v;
        }
      return pit;
    };
    const next = new Float64Array(layers * size);
    if (nStops === null) {
      const pit = pitFor(0);
      for (let L = 0; L < layers; L++)
        for (let c = 0; c < cn; c++)
          for (let a = 0; a < a1; a++)
            for (let m = 0; m < mn; m++) {
              const j = at(L, c, a, m);
              next[j] = Math.min(stay[j] as number, pit[m] as number);
            }
    } else {
      for (let L = 0; L < layers; L++) {
        const pit = L === 0 ? null : pitFor(L - 1);
        for (let c = 0; c < cn; c++)
          for (let a = 0; a < a1; a++)
            for (let m = 0; m < mn; m++) {
              const j = at(L, c, a, m);
              next[j] = pit ? Math.min(stay[j] as number, pit[m] as number) : (stay[j] as number);
            }
      }
    }
    w = next;
  }
  return w;
}

export function solve(problem: DPProblem): DPSolution {
  const n = problem.total_laps;
  const A = problem.a_max;
  const cn = problem.compounds.length;
  const mn = 1 << cn;
  const a1 = A + 1;
  const lt = new Float64Array(cn * A * n);
  for (let c = 0; c < cn; c++)
    for (let a = 0; a < A; a++)
      for (let i = 0; i < n; i++)
        lt[(c * A + a) * n + i] = (((problem.lap_time_s[c] as number[][])[a]) as number[])[i] as number;
  const slow = problem.slowdown_s;
  const pitLoss = problem.pit_loss_s;
  const termOk = Array.from({ length: mn }, (_, m) => popcount(m) >= problem.min_dry_compounds);
  const newmask = Array.from({ length: cn }, (_, k) => Array.from({ length: mn }, (_, m) => m | (1 << k)));
  const tables: Tables = { n, cn, A, mn, lt, termOk, newmask };

  const layer = cn * a1 * mn * 3;
  const idx = (c: number, a: number, m: number, s: number) => ((c * a1 + a) * mn + m) * 3 + s;
  let next = new Float64Array(layer);
  for (let c = 0; c < cn; c++)
    for (let a = 0; a < a1; a++)
      for (let m = 0; m < mn; m++)
        for (let s = 0; s < 3; s++) next[idx(c, a, m, s)] = termOk[m] ? 0 : Infinity;
  const policy = new Int8Array(n * layer).fill(STAY);
  let value0 = next;

  for (let i = n - 1; i >= 0; i--) {
    const g = i === n - 1 ? next : expect(next, transitionMatrix(problem.hazard, i + 1));
    const cur = new Float64Array(layer).fill(Infinity);
    // stay[c, a < a_max, m, s] = lt + slow[s] + g[c, a + 1, m, s]
    for (let c = 0; c < cn; c++)
      for (let a = 0; a < A; a++) {
        const l = ltAt(tables, c, a, i);
        for (let m = 0; m < mn; m++)
          for (let s = 0; s < 3; s++)
            cur[idx(c, a, m, s)] = l + (slow[s] as number) + (g[idx(c, a + 1, m, s)] as number);
      }
    if (i >= 1) {
      const best = new Float64Array(mn * 3);
      const arg = new Int8Array(mn * 3);
      for (let m = 0; m < mn; m++)
        for (let s = 0; s < 3; s++) {
          let bv = Infinity;
          let bk = 0;
          for (let k = 0; k < cn; k++) {
            const v =
              (pitLoss[s] as number) + (slow[s] as number) + ltAt(tables, k, 0, i) +
              (g[idx(k, 1, (newmask[k] as number[])[m] as number, s)] as number);
            if (v < bv) {
              bv = v;
              bk = k;
            }
          }
          best[m * 3 + s] = bv;
          arg[m * 3 + s] = bk;
        }
      const off = i * layer;
      for (let c = 0; c < cn; c++)
        for (let a = 0; a < a1; a++)
          for (let m = 0; m < mn; m++)
            for (let s = 0; s < 3; s++) {
              const j = idx(c, a, m, s);
              const b = best[m * 3 + s] as number;
              if (b < (cur[j] as number)) {
                policy[off + j] = arg[m * 3 + s] as number;
                cur[j] = b;
              }
            }
    }
    next = cur;
    if (i === 0) value0 = cur;
  }

  const pi = marginals(problem);
  const sc = problem.start_compound;
  const ac = problem.start_age;
  const m0 = 1 << sc;
  const pi0 = pi[0] as number[];
  let expected = 0;
  for (let s = 0; s < 3; s++) {
    const q = pi0[s] as number;
    if (q > 0) expected += q * (value0[idx(sc, ac, m0, s)] as number);
  }

  const { plan, rc, rm } = greenRollout(problem, policy);
  const scReaction = new Uint8Array(n * a1);
  const vscReaction = new Uint8Array(n * a1);
  for (let i = 1; i < n; i++)
    for (let a = 0; a < a1; a++) {
      const base = i * layer;
      scReaction[i * a1 + a] =
        (policy[base + idx(rc[i] as number, a, rm[i] as number, TrackState.SC)] as number) !== STAY ? 1 : 0;
      vscReaction[i * a1 + a] =
        (policy[base + idx(rc[i] as number, a, rm[i] as number, TrackState.VSC)] as number) !== STAY ? 1 : 0;
    }

  const pitC: number[] = [];
  const slowC: number[] = [];
  for (let i = 0; i < n; i++) {
    const row = pi[i] as number[];
    pitC.push((row[0] as number) * (pitLoss[0] as number) + (row[1] as number) * (pitLoss[1] as number) + (row[2] as number) * (pitLoss[2] as number));
    slowC.push((row[0] as number) * (slow[0] as number) + (row[1] as number) * (slow[1] as number) + (row[2] as number) * (slow[2] as number));
  }
  const oIdx = (L: number, size: number) => L * size + (sc * a1 + ac) * mn + m0;
  const olSize = cn * a1 * mn;
  const open = openLoop(tables, pitC, slowC, null)[oIdx(0, olSize)] as number;
  const fam = openLoop(tables, pitC, slowC, MAX_FAMILY_STOPS);
  const stopFamilyS: Record<number, number> = {};
  for (let r = 1; r <= MAX_FAMILY_STOPS; r++) stopFamilyS[r] = fam[oIdx(r, olSize)] as number;

  return {
    expectedTimeS: expected,
    policy,
    greenPlan: plan,
    openLoopTimeS: open,
    scOptionValueS: Number.isFinite(open) ? open - expected : Infinity,
    stopFamilyS,
    scReaction,
    vscReaction,
  };
}

function greenRollout(
  p: DPProblem,
  policy: Int8Array,
): { plan: Stop[]; rc: number[]; rm: number[] } {
  const A = p.a_max;
  const cn = p.compounds.length;
  let c = p.start_compound;
  let a = p.start_age;
  let m = 1 << c;
  const plan: Stop[] = [];
  const rc: number[] = [];
  const rm: number[] = [];
  for (let i = 0; i < p.total_laps; i++) {
    rc.push(c);
    rm.push(m);
    const act = policy[stateIndex({ a_max: A, compounds: p.compounds }, i, c, Math.min(a, A), m, TrackState.GREEN)] as number;
    if (act !== STAY) {
      plan.push({ lap: i + 1, compound: act });
      c = act;
      a = 0;
      m |= 1 << act;
    }
    a += 1;
  }
  void cn;
  return { plan, rc, rm };
}

/** One character per policy entry, as in the golden files: "-" for STAY else the digit. */
export function policyString(policy: Int8Array): string {
  let s = "";
  for (let i = 0; i < policy.length; i++) {
    const v = policy[i] as number;
    s += v < 0 ? "-" : String(v);
  }
  return s;
}
