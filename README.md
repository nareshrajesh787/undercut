# Undercut

Probabilistic F1 race-strategy engine: a Bayesian lap-time model, a closed-loop safety-car-aware
pit optimizer, pre-registered forecasts scored in public, and a static site with an in-browser engine.

Status: Phase 1 (foundation and data). No model metrics have been measured yet ("not yet measured").
See `SPEC.md` for scope and `docs/data_card.md` for the data lake.

Not affiliated with Formula 1, the FIA or any team. Timing data comes from
[TracingInsights](https://github.com/TracingInsights) (Apache-2.0).

## Commands

```
uv sync          # install
make data        # build the Parquet lake from pinned source SHAs
make test        # pytest (unit, data contracts, golden, property)
make lint        # ruff + mypy
make gate-1      # Phase 1 acceptance gate
```
