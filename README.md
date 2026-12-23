# Undercut

[![CI](https://github.com/nareshrajesh787/undercut/actions/workflows/ci.yml/badge.svg)](https://github.com/nareshrajesh787/undercut/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Live site](https://img.shields.io/badge/live%20site-undercut--inky.vercel.app-0e3a52)](https://undercut-inky.vercel.app)

A probabilistic race-strategy engine built on public timing data. A Bayesian lap-time model sharpens
as a race unfolds, a closed-loop optimizer decides when to pit and what to do if a safety car comes
out, and every forecast is registered before the race and scored in public. A static site runs the
same engine in your browser.

**Live site:** https://undercut-inky.vercel.app · Unofficial research project: for study, **not a tool for
financial or live race decisions**.

![Demo: the night-race home with every driver's stints, the interactive undercut, and the full-field race replay](docs/demo.gif)

[Narrated walkthrough with sound (about 2 minutes, download)](https://github.com/nareshrajesh787/undercut/releases/download/demo-video/demo.mp4)

## The result, up front

Everything in this section is read from files that `make eval` writes to `reports/`; nothing is
typed in by hand. Median over 2024 to 2026 dry races, forecasting the rest of the race from the
laps seen up to half distance (SPEC §8).

| Model | Lap RMSE (s) | Remaining-time error (s) | 80% interval coverage |
| --- | --- | --- | --- |
| M0, a driver's mean lap so far | 1.58 | 30.5 | n/a |
| M0b, M1 without shared learning | 0.85 | 9.23 | 0.818 |
| **M1, the Bayesian lap-time model** | **0.81** | **9.17** | 0.808 |

The honest reading:

- **Most of the gain comes from modelling each driver and tyre, not from the shared priors.** M1
  beats M0b at 50% and 75% distance on lap RMSE, but the gap is small, and at 25% distance M0b is as
  good on remaining-time error (`reports/summary.md`).
- **The safety-car hazard model (M3) wins narrowly.** Its 2026 log-loss is 0.0915 against 0.0920 for
  a constant rate, and it does not beat a constant rate that weights the current season more
  heavily (`docs/decisions.md`).
- **The era-shift study** (`reports/era_shift.md`) asks how many laps of in-race data it takes to
  recover from the 2026 regulation change.
- **The six worst races** for M1 are diagnosed in `reports/error_gallery.md`, with causes assigned
  by fixed rules from the data. Some stay unexplained.
- **No pre-registered forecast has been counted yet.** The pipeline has been replayed on a finished
  race as a dry run, and dry runs are never counted. The first real test is the next race the
  pipeline can ingest.

## Architecture: how it works

```mermaid
flowchart LR
  subgraph Inputs
    TI[TracingInsights repos<br/>session timing JSON]
    RU[rules/*.yaml<br/>tyre rules per season]
  end
  TI --> ING[Ingest: pinned commits,<br/>pandera contracts, cleaning rules]
  ING --> LAKE[(Parquet lake<br/>laps, stints, pit stops,<br/>neutralizations)]
  LAKE --> M[Models<br/>M0, M0b, M1 lap time<br/>M2 pit loss, M3 hazard]
  RU --> S[Strategy: closed-loop DP<br/>+ Monte Carlo simulator]
  M --> S
  M --> EV[Eval: leak-free backtest at<br/>25%, 50%, 75% of the race]
  EV --> REP[reports/<br/>CSV, PNG, error gallery]
  S --> FC[Forecast: registered<br/>before the race]
  M --> FC
  FC --> SC[Score: after the race,<br/>by a separate job]
  REP --> SITE[Static site + TypeScript engine<br/>in a web worker]
  FC --> SITE
  SC --> SITE
```

- **Ingest** (`src/undercut/ingest/`). Session-level JSON from TracingInsights, pinned by commit in
  `data/manifest.json`, checked by data contracts and cleaned by fixed rules (pit laps, lap 1,
  neutralized laps, restarts, wet compounds, slow outliers).
- **Models** (`src/undercut/models/`). M1 is a Gaussian linear lap-time model with an exact
  conjugate update, so it can learn lap by lap. Priors come from earlier races only, and tests
  perturb future laps to prove nothing leaks.
- **Strategy** (`src/undercut/strategy/`). A stochastic dynamic program over lap, tyre, tyre age,
  compounds used and track state, with a Markov safety-car hazard. It reports what a stop is worth
  under green and under a safety car.
- **Forecasts** (`src/undercut/forecast/`). Written once, tagged and released with a SHA-256 before
  the race; CI rejects any edit to an existing forecast file. Scores are written after the race by
  a separate job.
- **The site** (`web/`). A static Next.js export. The TypeScript engine in `web/lib/engine/` ports
  the optimizer, simulator and conjugate update, and is tested against golden cases from the Python
  code. Python is the source of truth.
- **Gates.** Each phase ends with an executable gate (`scripts/gates/`), and CI runs the earlier ones
  so a later change cannot break them.

## Reproduce

```bash
uv sync                      # Python 3.12, pinned by uv.lock
make data                    # build the Parquet lake from the pinned source commits
make all                     # data, test, lint, eval, site: rebuilds reports/ and site-data/
make gate-1                  # phase acceptance gates (gate-1 .. gate-5)
cd web && pnpm install && pnpm test   # TypeScript engine, including Python parity
uv run undercut forecast <season> <round> --dry-run   # replay a finished race
```

`make all` from a clean clone regenerates `reports/`, `site-data/` and the golden test cases byte
for byte (gate 5 checks it). See `CLAUDE.md` for every command and `SPEC.md` for scope, models and
acceptance criteria.

## Repository layout

```
src/undercut/ingest/    fetch, parse, clean, data contracts       models/    M0, M0b, M1, M2, M3
src/undercut/strategy/  dynamic program and simulator             eval/      backtest, reports, gallery
src/undercut/forecast/  forecast and score builders               export/    site-data and golden cases
rules/                  tyre rules per season (data, not code)    data/      manifest of pinned sources
reports/                committed evaluation outputs              forecasts/ scores/   pre-registered record
web/                    Next.js app + TypeScript engine           scripts/gates/       phase gates
docs/                   model card, data card, decisions, worklog
```

## Limitations

- Timing data only: no telemetry, no tyre-set identity, and no knowledge of energy deployment under
  the 2026 rules. Races are assumed dry; wet races are out of scope.
- The lap-time model has no traffic term, and the engine has no team-specific wear. The browser
  sandbox has no tyre-cliff term, so its absolute times are indicative.
- Pit-window and stop-count forecasts only reflect tyre-wear uncertainty. They do not model
  strategy variety or traffic, and the first dry-run replay scored poorly on pit windows.
- Starting tyres come from each driver's fastest qualifying lap, which is an approximation.
- Counterfactuals are model estimates with ranges, never facts about what would have happened.
- A race has to be in the data before it can be replayed. Live forecasts for an upcoming weekend
  are not verified yet.

## Data and attribution

Timing data: [TracingInsights](https://github.com/TracingInsights) (Apache-2.0), pinned by commit
in `data/manifest.json`. Cross-checks used [FastF1](https://github.com/theOehrly/Fast-F1) (MIT) on
the owner's machine only. Fonts, data and marks are covered in [NOTICE.md](NOTICE.md). Model card: [docs/model_card.md](docs/model_card.md). Data card:
[docs/data_card.md](docs/data_card.md). Code: MIT ([LICENSE](LICENSE)).

## Disclaimer

Unofficial. Not affiliated with Formula 1, the FIA or any team. Names and marks belong to their
owners. No official imagery or fonts are used. Non-commercial.
