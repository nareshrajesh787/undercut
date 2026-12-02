# Undercut

A probabilistic race-strategy engine built on public timing data: a Bayesian lap-time model that
sharpens as a race unfolds, a closed-loop pit optimizer that decides when to stop under a safety
car, pre-registered forecasts scored in public, and a static site that runs the engine in the
browser. Live site: <https://undercut-inky.vercel.app>.

Unofficial. Not affiliated with Formula 1, the FIA or any team.

## Results

Everything here is read from files that `make eval` writes to `reports/`; nothing is typed in
by hand. Median over 2024 to 2026 dry races, forecasting the rest of the race from the laps seen
up to half distance (SPEC §8):

| Model | Lap RMSE (s) | Remaining-time error (s) | 80% interval coverage |
|---|---|---|---|
| M0, a driver's mean lap so far | 1.58 | 30.5 | n/a |
| M0b, M1 without shared learning | 0.85 | 9.23 | 0.818 |
| M1, the Bayesian lap-time model | 0.81 | 9.17 | 0.808 |

- M1 beats M0b at 50% and 75% distance on lap RMSE, but the gap is small, and at 25% distance
  M0b is as good on remaining-time error (see `reports/summary.md`). Most of the gain over M0
  comes from per-driver, per-compound modelling, not from the shared priors.
- The safety-car and virtual-safety-car hazard model (M3) has a 2026 log-loss of 0.0915 against
  0.0920 for a constant rate. That is a small win against a plain constant rate, and it does
  not beat a constant rate that weights the current season more heavily (`docs/decisions.md`).
- The era-shift study (`reports/era_shift.md`) asks how many laps of in-race data it takes to
  recover from the 2026 regulation change.
- The six worst races for M1 are diagnosed in `reports/error_gallery.md`.
- No pre-registered forecast has been counted yet. The pipeline has been replayed on a finished
  race as a dry run, and dry runs are never counted.

## Architecture

```
TracingInsights repos ──► ingest (cron) ──► Parquet lake (Release asset)
                                                │
                    models (M0, M0b, M1, M2, M3) + strategy (DP, simulator) + eval
                          │                  │                    │
                      reports/        forecast / score       export (site-data/, golden cases)
                                       forecasts/, scores/           │
                                                                static site + TypeScript engine
```

The TypeScript engine in `web/lib/engine/` ports the optimizer, the simulator and the
conjugate update, and is tested against golden cases produced by the Python code. Python is the
source of truth.

## Run it

```
uv sync            # install
make all           # data, test, lint, eval, site: rebuilds reports/ and site-data/
make gate-<N>      # phase acceptance gates
cd web && pnpm test
```

`make all` from a clean clone regenerates `reports/` byte for byte. See `CLAUDE.md` for all
commands and `SPEC.md` for scope, models and acceptance criteria.

## Limitations

- Timing data only: no telemetry, no tyre-set identity, and no knowledge of energy deployment
  under the 2026 rules. Races are assumed dry; wet races are out of scope.
- The lap-time model has no traffic term and no team-specific wear in the public engine, and the
  browser sandbox has no tyre-cliff term, so its absolute times are indicative.
- Pit-window and stop-count forecasts only reflect tyre-wear uncertainty. They do not model
  strategy variety or traffic, and the first dry-run replay scored poorly on pit windows.
- Starting tyres come from each driver's fastest qualifying lap, which is an approximation.
- Counterfactuals are model estimates with ranges, never facts about what would have happened.
- A race has to be in the data before it can be replayed. Live forecasts for an upcoming
  weekend are not verified.

## Attribution

Timing data: [TracingInsights](https://github.com/TracingInsights) (Apache-2.0), pinned by commit
in `data/manifest.json`. Cross-checks used [FastF1](https://github.com/theOehrly/Fast-F1) (MIT) on
the owner's machine only. This project is released under the MIT license (`LICENSE`).

## Disclaimer

Unofficial. Not affiliated with Formula 1, the FIA or any team. Names and marks belong to their
owners. No official imagery or fonts are used. Non-commercial.
