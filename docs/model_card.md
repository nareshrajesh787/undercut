# Model card

Unofficial. Not affiliated with Formula 1, the FIA or any team.

Scope: the lap-time, pit-loss and safety-car hazard models and the strategy optimizer in this
repository (SPEC §6 and §7). Every metric below is read from `reports/` (written by `make eval`);
a number that is not in a committed file is not claimed.

## Intended use

Studying how well public timing data supports race-strategy forecasts, and exploring
counterfactual pit plans on past races. Not for financial decisions, not for real-time decisions, and not a
statement about what any team did or should have done. Counterfactuals are model estimates with
ranges.

## Data

Session-level timing JSON from TracingInsights, 2022 to 2026, pinned by commit in
`data/manifest.json` and cleaned into six Parquet tables (`docs/data_card.md`). Counts against the
SPEC reference are in `reports/data_counts.csv`: 112 races, 124920 race laps, 98 dry races. Telemetry,
radio and images are never used. Laps are cleaned by fixed rules (pit laps, lap 1, neutralized
laps, restarts, wet compounds, slow outliers); the order is in `src/undercut/ingest/clean.py`.

## Rules

Tyre rules are data in `rules/<season>.yaml`: at least two dry compounds in a dry race, the
compound range, and the 2025 Monaco two-stop rule. Each rule cites a source URL. The strategy
optimizer rejects any plan that breaks them (tested).

## Models

- **M0:** a driver's mean clean lap so far, held flat. The baseline.
- **M0b:** per-driver pace and per-compound offsets and wear slopes, with fixed shared terms.
- **M1:** M0b with the shared terms learned, by an exact conjugate Gaussian update, from earlier
  races and then from the laps seen in the current race. Predictive intervals are recalibrated by
  split-conformal scaling from earlier races only.
- **M2:** pit-loss distribution per circuit and track state, from earlier races.
- **M3:** per-lap probability of a safety car or virtual safety car, from earlier races.
- **Optimizer:** a stochastic dynamic program over lap, tyre compound, tyre age, compounds used
  and track state, with a Monte Carlo simulator for finishing-time distributions.

## Splits and leakage

Evaluation covers dry races from 2024 to 2026 at 25%, 50% and 75% of race distance. A forecast for
race R uses only laps of R up to the cutoff (cleaned again with only those laps) and anything
from races that started earlier. Tests perturb future laps, later races and the target race's own
future and require the forecast not to change. M3 is evaluated on the 2026 season.

## Metrics

Median over races (`reports/summary_lap.csv`). At half distance, remaining-time error is 30.54 s for
M0, 9.23 s for M0b and 9.17 s for M1; lap RMSE is 1.58 s, 0.85 s and 0.81 s. At 75% distance M1's
remaining-time error is 4.03 s. At 25% distance M1 is 15.81 s and M0b is 15.80 s, so M1 gives no
gain there. M3's pooled 2026 log-loss is 0.0915 against 0.0920 for a constant rate; it does not
beat a constant rate that weights the current season more heavily (`docs/decisions.md`).

## Calibration

M1's 80% intervals cover 0.808 of target laps at half distance after recalibration and 0.796
before it (`reports/summary.md`). The 50% intervals cover 0.518 at half distance.

## Era shift

2026 changed the regulations. `reports/era_shift.md` compares priors from 2022 to 2025 only,
priors updated race by race, and in-race updating only, over 20 dry 2026 races. At half distance
the remaining-time error is 8.65 s, 8.58 s and 6.74 s for settings a, b and c.

## Limitations

- Dry races only. Rain and red flags are scored as out of scope or flagged.
- No traffic term, no team-specific wear in the shipped engine, no tyre-cliff term in the browser
  sandbox, and no knowledge of 2026 energy deployment.
- Pit-window and stop-count forecasts reflect only wear uncertainty.
- The six worst races and their causes are in `reports/error_gallery.md`; the causes are assigned
  by fixed rules and some races remain unexplained.
- Small samples: 20 dry 2026 races for the era-shift study, and a short M3 history in 2026.
- Forecast scores are public but few; none has been counted yet.

## Attribution

Timing data: TracingInsights (Apache-2.0). Cross-checks: FastF1 (MIT), on the owner's machine only.
This project is MIT licensed.

## Disclaimer

Unofficial. Not affiliated with Formula 1, the FIA or any team. Names and marks belong to their
owners. No official imagery or fonts are used.
