// Home-page undercut illustration (SPEC §10.3). A deterministic two-car model that uses the
// engine's lap-time form, level + delta_c + beta_c * age + phi * lap, with fitted parameters
// exported for one race (site-data/params/<id>.json). It is a model estimate, not a forecast,
// and it does not touch the strategy engine in lib/engine/.

export interface RaceParams {
  season: number;
  round: number;
  circuit_name: string;
  compounds: string[];
  delta_s: number[];
  beta_s_per_lap: number[];
  phi_s_per_lap: number;
  level_s: number;
  pit_loss_s: number[];
}

export interface Scenario {
  /** laps simulated */
  laps: number;
  /** tyre age of both cars on lap 0 */
  startAge: number;
  /** race lap number that scenario lap 0 corresponds to (for the phi term) */
  raceLap0: number;
  /** lap on which the rival (the car ahead) stops */
  rivalStopLap: number;
  /** chaser's gap behind the rival at the start, seconds */
  startGapS: number;
  /** index into compounds: the worn tyre both cars start on */
  oldK: number;
  /** index into compounds: the fresh tyre both cars fit */
  newK: number;
}

export interface Outcome {
  /** seconds the chaser trails the rival at the end of lap j (index 0 = start). Negative = ahead. */
  gapS: number[];
  /** seconds gained from tyres alone (pit loss excluded), end of lap j */
  tyreGainS: number[];
  lapTimeS: { leader: number[]; chaser: number[] };
}

function lapTime(p: RaceParams, sc: Scenario, lap: number, stopLap: number): number {
  const stopped = lap > stopLap;
  const k = stopped ? sc.newK : sc.oldK;
  const age = stopped ? lap - stopLap : sc.startAge + lap;
  return p.level_s + p.delta_s[k]! + p.beta_s_per_lap[k]! * age + p.phi_s_per_lap * (sc.raceLap0 + lap);
}

export function simulate(p: RaceParams, sc: Scenario, chaserStopLap: number): Outcome {
  const stopLoss = p.pit_loss_s[sc.newK]!;
  const gapS = [sc.startGapS];
  const tyreGainS = [0];
  const leader: number[] = [];
  const chaser: number[] = [];
  for (let lap = 1; lap <= sc.laps; lap++) {
    const l = lapTime(p, sc, lap, sc.rivalStopLap);
    const c = lapTime(p, sc, lap, chaserStopLap);
    const lPit = lap === sc.rivalStopLap ? stopLoss : 0;
    const cPit = lap === chaserStopLap ? stopLoss : 0;
    leader.push(l + lPit);
    chaser.push(c + cPit);
    gapS.push(gapS[lap - 1]! + (c + cPit) - (l + lPit));
    tyreGainS.push(tyreGainS[lap - 1]! + l - c);
  }
  return { gapS, tyreGainS, lapTimeS: { leader, chaser } };
}

/** Gap at a fractional lap t, by linear interpolation. */
export function gapAt(o: Outcome, t: number): number {
  const n = o.gapS.length - 1;
  const x = Math.min(n, Math.max(0, t));
  const i = Math.min(n - 1, Math.floor(x));
  return o.gapS[i]! + (o.gapS[i + 1]! - o.gapS[i]!) * (x - i);
}
