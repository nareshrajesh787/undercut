// Shapes of site-data/ files (SPEC §10.4; written by src/undercut/export/site.py).
export interface RaceIndexEntry {
  event_name: string;
  id: string;
  round: number;
  season: number;
  total_laps: number;
}
export interface Stint {
  compound: string;
  start_lap: number;
  end_lap: number;
}
export interface Advice {
  lap: number;
  green: string;
  sc: string;
}
export interface DriverReplay {
  driver: string;
  stints: Stint[];
  advice: Advice[];
}
export interface Neutralization {
  type: string;
  start_lap: number;
  end_lap: number;
}
export interface WearPoint {
  lap: number;
  /** compound -> [mean, sd] of the wear slope in s per lap */
  beta: Record<string, [number, number]>;
}
export interface RaceData {
  season: number;
  round: number;
  circuit_key: number;
  circuit_name: string;
  event_name: string;
  total_laps: number;
  neutralizations: Neutralization[];
  wear: WearPoint[];
  drivers: DriverReplay[];
}
export interface LapModelRow {
  cutoff: number;
  median_lap_rmse_s: number;
  median_remaining_time_medae_s: number;
  model: string;
  pooled_coverage_80: number | null;
}
export interface Summary {
  dry_runs: Record<string, unknown>[];
  hazard: { model: string; pooled_log_loss: number }[];
  headline: {
    m1_remaining_time_error_50_s: number;
    n_eval_races: number;
    n_forecasts_counted: number;
  };
  lap_models: LapModelRow[];
  track_record: Record<string, unknown>[];
}
export interface DegEra {
  compound: string;
  era: string;
  n_races: number;
  p10: number;
  p50: number;
  p90: number;
}
export interface DegRace {
  circuit_key: number;
  circuit_name: string;
  compound: string;
  round: number;
  season: number;
  slope_s_per_lap: number;
}
export interface GalleryRace {
  season: number;
  round: number;
  event_name: string;
  remaining_time_medae_s: number;
  cause: string;
  evidence: string;
}
export interface Deg {
  by_era: DegEra[];
  by_race: DegRace[];
}

export interface SiteParams {
  season: number;
  round: number;
  circuit_name: string;
  total_laps: number;
  compounds: string[];
  /** extra seconds per lap for every car, by track state [green, SC, VSC] */
  slowdown_s: number[];
  /** extra seconds a stop costs, by track state [green, SC, VSC] */
  pit_loss_s: number[];
  hazard: { sc_entry: number[]; vsc_entry: number[]; sc_exit: number; vsc_exit: number };
}
