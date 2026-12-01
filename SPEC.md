# SPEC.md — Undercut: a probabilistic F1 race-strategy engine

Status: v1 spec, updated 2026-12-01. This file is the source of truth for scope and acceptance criteria. If code and spec disagree, raise it in the PR; never silently diverge.

---

## 1. One-paragraph summary

Undercut forecasts how the rest of a Formula 1 race will play out for each driver. It recommends a pit policy that reacts to safety cars, and it updates its beliefs lap by lap as the race unfolds. Before each race, it publishes a timestamped forecast and scores that forecast in public afterward. It is built on free public timing data (2022–2026). It ships as a Python package (the source of truth), an automated forecasting pipeline on GitHub Actions, and a static website with an in-browser strategy engine. Hosting costs $0. It is unofficial, non-commercial and unaffiliated with Formula 1.

## 2. Why this design (evidence from the feasibility study)

A feasibility study on 112 races (124,920 laps, 2022–2026) shaped every major decision:

| Finding | Number | Design consequence |
|---|---|---|
| Safety cars are common | 1.31 SC/VSC periods per race; 38–73% of races have a full SC; 21% of deployments fall on laps 1–3 | SC state is part of the optimizer. The output is a closed-loop **policy**, not a fixed plan. |
| Circuit history predicts tyre wear weakly | Year-over-year correlation of a circuit's degradation was r = 0.82 for 2022→23, then 0.31, 0.28, 0.33 | History is only a weak prior. The value is in **in-race Bayesian updating**. |
| Practice long runs predict tyre wear weakly | r = 0.41 (89 races); CV error 21.8 ms/lap against 22.1 for a constant guess | Pre-race forecasts carry wide, honest intervals. |
| In-race updating works | At half distance, median error on a driver's remaining race time: flat baseline 29.6 s, prior-only 10.6 s, Bayesian update 9.0 s. Lap RMSE: 1.58, 0.87, 0.78 s. The result held in each of 2024, 2025 and 2026 | This is the headline capability. |
| Fuel and tyre wear can't be told apart early in a race | At 25% distance, a loose fuel prior gave 1.04 s lap RMSE against 0.93 s for prior-only; a tight prior gave 0.96 s | A physics-informed fuel prior is mandatory. |
| Fuel/evolution slope is stable | −0.048 to −0.060 s/lap across seasons (median about −0.055) | Fuel prior: −0.055 ± 0.005 s/lap. |
| Traffic is real but local | Within 0.5 s of the car ahead: +0.36 s/lap (median). 0.5–1 s: +0.03. More than 2 s: none | A cheap piecewise traffic term. |
| Pit loss varies within a race | Reference vs empirical: r = 0.71, median gap 0.84 s; within-race IQR 2.4 s | Pit loss is a distribution with a slow-stop tail. |
| The DP is fast and correct | Matched brute force exactly (Bahrain 2025); 0.3 s per solve in naive Python | Vectorize it so the browser can run it live. |
| The advisor is plausible | The hindsight-optimal stop count matched the field's most common count in 67% of 54 dry races | It's a sanity check, not a headline. Tyre-cliff parameters need fitting. |
| Strategy is genuinely contested | Dry-race finishers: 1-stop 41%, 2-stop 40%, 3-stop 13% | The forecast of the field's stop-count distribution is meaningful. |

What we deliberately do **not** headline: "model-estimated time saved versus the real strategy." A hindsight optimum beats reality by construction. It is reported only as a secondary, clearly labelled model estimate with a range.

## 3. Prior art and positioning

- **TUM race-simulation** (Heilmeier et al.): a Monte Carlo race simulator with a neural-network "virtual strategy engineer." It is academic, offline, and has no public scored forecasts.
- **F1 StratLab**: a multi-agent LangGraph system around several ML models (lap time, degradation, overtakes, SC). It describes no pit optimizer and no race simulation.
- **Academic DP work** (Aguad & Thraves, EJOR 2024; Avella et al. 2026): dynamic programming and game theory for pit stops. No live product and no calibration study.
- **Many FastF1 hobby repos**: plots and notebooks with no held-out evaluation.

Undercut's differentiators, in priority order:
1. **Pre-registered forecasts scored in public.** This is the trust signal.
2. **Calibrated uncertainty**, with stated interval coverage and conformal recalibration.
3. **Bayesian in-race updating**, with a measured improvement over baselines.
4. A **closed-loop SC policy**, the **SC option value** and **pit windows derived from posterior uncertainty**.
5. An **era-shift study** on the 2026 regulation change.
6. A **zero-server product**: an in-browser engine checked for parity against Python.

## 4. Scope

### In scope (v1)
- Dry Grand Prix races from 2022–2026. Training and evaluation use 2022–2026, keyed by circuit.
- Single-driver strategy optimization and simulation. The rest of the field enters only through traffic and through what all drivers' laps reveal about shared parameters.
- Pre-registered forecasts. **Abu Dhabi 2026 (qualifying Sat Dec 5, race Sun Dec 6)** is a stretch target, attempted only if gates 1–3 pass by Fri Dec 4. It is not a sprint weekend, so FP1–FP3 are available. Otherwise the first official pre-registration is the 2027 season opener. Dry runs are replays of completed races through the same pipeline, labelled `dry_run: true`.
- A static website with 6 pages (§10).

### Out of scope (v1). The README states each of these.
- Live, real-time data (paid on OpenF1; not needed).
- Wet races: flagged, excluded from fitting, and scored as "out of scope" when they happen.
- Sprint races as targets. Sprint weekends are still ingested; forecasts on sprint weekends use FP1 only.
- 2026 energy deployment and active aero (absorbed as noise and an era term).
- Team radio, car damage, driver feel, rivals' intentions, tyre-set inventory.
- Betting framing of any kind.

### Stretch (v2, only after v1 acceptance)
- Full-field position-aware Monte Carlo with an overtaking model (M5). It answers "would the undercut have worked?" in finishing positions.
- Tyre-set inventory in the DP state.
- An optional FastAPI service on a free Hugging Face Space.

## 5. Data

### 5.1 Sources

| Source | Role | Access | License / terms |
|---|---|---|---|
| TracingInsights season repos `github.com/TracingInsights/<year>` | **Primary.** Per-lap compound, tyre age, fresh/used, stint, pit in/out, track status, position, weather; race-control messages; session info; circuit file with pit-loss references (`PitLossNormal`, `PitLossSC`, `PitLossVSC`) | Sparse git checkout of session-level JSON only. Updated about 30 min after each session. Works from sandboxed cloud agents. | Apache-2.0; attribution appreciated |
| FastF1 (MIT) | Secondary: local spot-check validation | Python library over F1 live timing. **Blocked in cloud sandboxes**, so use it only on a local machine | Unofficial; non-commercial |
| OpenF1 | Optional: interval data if needed | REST, 3 req/s and 30 req/min, 2023 onward. Also blocked in cloud sandboxes | CC BY-NC-SA 4.0; educational and non-commercial |

**Sparse-checkout patterns (exact):**
```
/*/Race/session_laptimes.json
/*/Race/rcm.json
/*/Race/weather.json
/*/Race/corners.json
/*/Race/session_info.json
/*/Race/drivers.json
/*/Practice 1/session_laptimes.json
/*/Practice 2/session_laptimes.json
/*/Practice 3/session_laptimes.json
/*/Qualifying/session_laptimes.json
/*/Sprint/session_laptimes.json
```
**Never** check out `*_tel.json` (telemetry), `images/`, `radio/`, or `joblib/`. The repos contain official F1 imagery, which this project must not use.

Pin each season to a commit SHA in `data/manifest.json`. A rebuild from pinned SHAs must be byte-identical (excluding timestamps).

### 5.2 Raw format notes (verified)

- `session_laptimes.json` is column-oriented: keys map to equal-length arrays. Missing values are the **string** `"None"`.
- Useful keys: `time` (s), `lap`, `compound`, `stint`, `life` (tyre age in laps, includes prior use), `fresh`, `pos`, `status` (track status during the lap), `pin`/`pout` (pit in/out times, `"None"` if absent), `lST` (lap start session time), `drv`, `team`, `del` (lap deleted for track limits), `wTT` (track temp), `wAT` (air temp), `wR` (rain).
- `status` is a **concatenated string of codes**, e.g. `"124"`: 1 green, 2 yellow, 4 SC, 5 red, 6 VSC deployed, 7 VSC ending. Parse every character.
- `session_info.json` contains `total_laps`, `track_status` (time series) and `session_info.Meeting.Circuit`.
- `corners.json` contains `CircuitKey`, `CircuitName` and the pit-loss references.
- **Event names are not circuits.** The 2026 "Bahrain Grand Prix" was held at Sepang (Kuala Lumpur). 2026 has both a "Spanish Grand Prix" (Madrid, "Madring") and a "Barcelona Grand Prix" (Catalunya). Saudi Arabia 2026 was cancelled. **Every join uses `circuit_key`.**
- One 2025 folder name contains a non-ASCII character ("São Paulo Grand Prix"). Handle Unicode paths.

### 5.3 Lake (Parquet)

Published as a GitHub Release asset (`data-vYYYY.MM.DD`), never committed to the repo. `make data` downloads the asset or rebuilds it from source.

| Table | Grain | Columns (minimum) |
|---|---|---|
| `sessions` | session | season, round, event_name, circuit_key, circuit_name, session_type, total_laps, start_utc, is_sprint_weekend, is_wet |
| `laps` | driver × lap × session | season, round, circuit_key, session_type, driver, team, lap, lap_time_s, compound, tyre_age, fresh, stint, pit_in, pit_out, position, track_status_codes, prev_track_status_codes, lap_start_s, gap_ahead_s, track_temp_c, air_temp_c, rain, deleted, is_clean, exclude_reason |
| `stints` | driver × stint | compound, start_lap, end_lap, start_age, fresh, n_clean_laps |
| `neutralizations` | event | season, round, type (SC, VSC, RED), start_lap, end_lap, source |
| `pit_stops` | stop | driver, lap, loss_s (in-lap + out-lap − 2 × driver clean median), under (GREEN, SC, VSC) |
| `circuits` | circuit × season | pit_loss_ref_green, pit_loss_ref_sc, pit_loss_ref_vsc, street_circuit flag |

Data contracts: a **pandera** schema per table runs in CI (types, ranges, uniqueness of keys, allowed compounds).

### 5.4 Cleaning rules

- **Clean lap**: track status `"1"` on this lap **and** the previous lap; lap > 1; no pit in or pit out; compound ∈ {SOFT, MEDIUM, HARD}; race not wet; lap_time < 1.05 × race median of candidate clean laps; tyre age not null.
- **Wet race**: more than 5% of laps on INTERMEDIATE or WET.
- **Gap ahead**: lap_start_s minus lap_start_s of the car one position ahead on the same lap.
- Every excluded lap gets an `exclude_reason` (`not_green`, `restart`, `lap1`, `pit`, `wet_compound`, `wet_race`, `slow_outlier`, `missing_age`).
- **Reference counts to reproduce** (2022–2026 races as of 2026-11-11): 112 races, 124,920 laps, 98 dry races, 87,656 clean laps. Small differences are acceptable if explained in the data card.

### 5.5 Tyre rules (`rules/<season>.yaml`)

The rules are data, not code. Each rule carries a source URL.
- Dry race: at least 2 different dry compounds (2022–2026).
- 2025 Monaco only: at least 2 stops (3 sets). Not applied in 2026; the rule was removed in the final 2026 regulations.
- 2026: Pirelli compounds C1–C5 (C6 dropped). Compound labels in the data remain SOFT/MEDIUM/HARD.
- Red-flag tyre changes: not modelled in v1. Races with red flags are flagged in evaluation.
- A test fails if a race's season has no rules file.

## 6. Models

All models are fit with **no information from the target race** except the laps before the forecast cutoff. Seeds are fixed.

### 6.1 Lap-time model (M1): the centerpiece

For driver d, lap t, compound c, tyre age a, team k:

```
lap_{d,t} = μ_d + δ_c + (β_c + b_{k,c}) · a + κ_c · max(0, a − knee_c)² + φ · t + γ · (TrackTemp_t − ref) + τ(gap_{d,t}) + ε
ε ~ N(0, σ²)
```

| Term | Meaning | Prior |
|---|---|---|
| μ_d | driver race pace | vague, N(race mean, 50²) |
| δ_c | compound offset vs SOFT | hierarchical; ordering prior SOFT < MEDIUM < HARD (in pace); defaults 0.3, 0.6 s |
| β_c | linear wear rate | hierarchical: global → compound → circuit cluster → era; feasibility medians are about 0.045–0.058 s/lap |
| b_{k,c} | team-specific wear deviation | N(0, 0.015²), partially pooled. Shrinks to 0 with little data |
| κ_c, knee_c | tyre cliff | fit offline per compound and circuit cluster. Fixed during in-race updates |
| φ | fuel burn + track evolution | **N(−0.055, 0.005²)**. Must not be loosened without evidence |
| γ | track temperature | weak prior |
| τ(gap) | traffic | from M4; fixed during in-race updates |

**Inference.** The shared linear terms (δ, β, b, φ, γ) plus each driver's μ_d form a Gaussian linear model with a Gaussian prior. Update with **exact conjugate updates** (precision-weighted least squares). Target: under 5 ms per lap update in Python, and under 20 ms in TypeScript. The cliff terms enter as a fixed offset.

**Priors.** Learn the hierarchical prior means and variances offline from earlier races only, using empirical Bayes: the mean and variance of per-race estimates by group. A full NumPyro or PyMC model is optional, for the era-shift study only.

**Era.** 2026 gets an era offset on δ and β and 2× wider prior variance until 2026 data accumulates through race-by-race prior updates.

**Calibration.** Predictive intervals come from the posterior plus σ. If held-out 80% coverage falls outside 75–85%, apply **split-conformal recalibration**. Calibration residuals come from earlier races only, by cutoff fraction. Report coverage before and after.

### 6.2 Other models

| ID | Component | Method | Acceptance |
|---|---|---|---|
| M0 | Flat baseline | Driver's mean clean lap up to the cutoff | The floor |
| M0b | Prior-only | M1 structure; shared params at the prior; only μ_d fit | Beats M0 at every cutoff |
| M1b | Residual booster | LightGBM on M1 residuals (gap, temperature, lap, team, circuit); leave-races-out | Kept only if it beats M1 on held-out races; reported either way |
| M2 | Pit loss | Per circuit and condition (GREEN, SC, VSC): normal core around the reference/empirical blend plus an empirical slow-stop tail | Median absolute error ≤ 1.0 s on held-out races |
| M3 | Neutralization hazard | Discrete-time hazard per lap: lap-1 spike + base rate × circuit effect (partially pooled; street circuits higher); separate SC and VSC; empirical duration distributions | Log-loss beats a constant-rate baseline on 2026; reliability plot |
| M4 | Traffic | Piecewise: gap < 0.5, 0.5–1, 1–2 s; fit on residuals | Reduces M1 error at 50% cutoff |
| M5 (v2) | Overtaking | P(pass \| pace delta, circuit, DRS) | AUC + calibration on held-out races |

## 7. Strategy engine

### 7.1 Closed-loop stochastic DP

- **State**: lap t ∈ [1, N]; compound c; tyre age a ∈ [0, A_max]; used-compound bitmask m (3 bits); track state s ∈ {GREEN, SC, VSC}.
- **Actions**: stay out, or pit for compound c′ (new tyre, age resets).
- **Stage cost**: the lap time from M1 (posterior mean, or a posterior draw) + SC/VSC slow-down (measured from data) + pit loss from M2 for the current s, if pitting.
- **Transitions**: s follows a Markov chain. Entry hazard per lap comes from M3; exit uses a geometric approximation of the duration distribution.
- **Terminal**: feasible only if the rules are satisfied (≥ 2 dry compounds).
- **Objective**: expected race time. Option: CVaR₀.₈ (the mean of the worst 20% of outcomes), via scenario sampling.
- **Performance**: vectorize over (a, m) with numpy. Target ≤ 50 ms per full solve in Python, ≤ 150 ms in TypeScript.

**Outputs:**
1. **Policy table**.
2. **Green-flag plan**: the policy rolled out with no neutralization.
3. **SC reaction map**: for each lap × tyre age, whether to pit or stay out if an SC starts now (and the same for VSC).
4. **Stop-family values**: the expected time of the best 1-, 2- and 3-stop strategies.
5. **SC option value**: expected time of the open-loop best plan (same hazard, no reaction) minus the closed-loop policy. This is a new, quotable metric for how much reacting to safety cars is worth at each circuit.
6. **Pit windows from uncertainty**: solve the DP for K = 200 posterior draws (K = 30 in the browser, in a web worker). Report each stop's optimal lap as the P10–P50–P90 across draws. A "window" is therefore a real statement of uncertainty, not a hand-picked range.
7. **Decision breakdown** (the "why" panel): for the current recommendation, a component split computed from the model, with no LLM. It covers time lost per lap to tyre age if staying out, pit loss now versus expected pit loss later, SC option value forgone, and compound-rule pressure.

### 7.2 Monte Carlo simulator

- Inputs: a plan or policy, posterior draws for M1, M2 and M3, and N scenarios (default 2,000, seeded).
- Outputs: the race-time distribution (P10/P50/P90), lap traces at quantiles, and the probability each stop family is fastest.
- v2: full field with traffic + M5. Output: the finishing-position distribution.

### 7.3 Mid-race re-solve (replay)

At each replay lap: update M1 with laps ≤ t (all drivers), set the current state from the data, and re-solve from t. Precompute this for every lap of every race for the site JSON.

### 7.4 Required correctness tests

1. The DP equals brute force on all plans with ≤ 2 stops, on 5 no-SC races (tolerance 1e-6 s).
2. With hazard = 0, the closed-loop and open-loop optima are identical; SC option value = 0.
3. SC option value ≥ 0 always.
4. Monotonicity: scaling up the SC and VSC entry hazards never decreases the SC option value (open-loop minus closed-loop expected time).
5. Consistency: the simulator's mean time for a fixed policy equals the DP expected value within 0.5 s over 10,000 scenarios.
6. Rules: no output plan uses a single dry compound; no stint exceeds A_max.
7. Python and TypeScript parity on 50 golden cases: expected times within 1e-6 s, identical policies.
8. Property-based tests (hypothesis) for state transitions and rule feasibility.

## 8. Evaluation

Everything is produced by `make eval` into `reports/`. **Every number in the README or on the site must exist in a committed file under `reports/` or `scores/`.** CI checks this.

### 8.1 Splits
- **Rolling cutoff within a race (primary)**: at 25%, 50% and 75% of race distance, fit on laps ≤ the cutoff (all drivers) using priors built from earlier races only. Forecast every later clean lap given each driver's actual remaining stints.
- **Leave-season-out**: priors built from earlier seasons only. 2026 is the era-shift test.
- **Pre-registered (§9)**: frozen before the race.

Never use any lap from race R to build priors used to forecast race R.

### 8.2 Metrics and baselines

| Area | Metrics | Must beat |
|---|---|---|
| Lap forecast | RMSE per lap; median absolute error on remaining clean-lap time per driver; CRPS; 50% and 80% interval coverage | M0, M0b |
| Degradation | Absolute error of race-level wear slope (ms/lap) | constant guess |
| Pit loss | Median absolute error per circuit | reference alone |
| Hazard | Log-loss, Brier, reliability | constant rate |
| Advisor sanity | Stop-count agreement with the field's mode; pit-window overlap with podium finishers' stops; sensitivity to hazard and temperature | reported only |
| Counterfactual | Expected gap versus the driver's actual plan (P10–P90) | reported only, labelled as a model estimate |
| SC option value | By circuit, with interval | reported only |

### 8.3 Acceptance targets
- M1 beats M0b at the 50% and 75% cutoffs on 2024–2026 (median over races).
- M1's remaining-time median error at 50% is ≤ 10 s (feasibility: 9.0 s).
- 80% interval coverage is 75–85% after optional conformal recalibration.
- M3 log-loss beats constant rate on held-out 2026.
- Reproduce the feasibility baselines within 5% (M0 flat at 50%: 1.58 s lap RMSE, 29.6 s remaining-time error).

### 8.4 Era-shift study (`reports/era_shift.md`)
Compare forecast error on 2026 races under three settings: (a) priors from 2022–2025 only; (b) priors updated race by race through 2026; (c) in-race updating only (vague shared priors). Plot error against race-distance cutoff for each. The question: how many laps of in-race data does it take to recover from a regulation change?

### 8.5 Error gallery
The ≥ 6 worst races, each with a one-line diagnosed cause (rain, red flag, damage, unusual strategy, energy deployment, traffic). These are shown on the site.

## 9. Pre-registered forecasts

### 9.1 Timing
- Ingest runs about 1 h after each session. The forecast job runs about 1 h after **qualifying** and must finish before lights out.
- Practice provides wear priors (long-run stints, ≥ 6 consecutive laps, outlier-trimmed). Qualifying sets the grid, the starting tyres if known, and pace offsets only (low fuel).
- Dry runs: replay a completed race (first 2025 Abu Dhabi) through `workflow_dispatch`, using only data available before that race's start. These are labelled `dry_run: true` and never counted in the track record.
- First official pre-registration: Abu Dhabi 2026 if the Dec 4 go/no-go passes, otherwise the 2027 opener.

### 9.2 Forecast file `forecasts/<season>/<round>-<circuit_key>.json`
- `generated_utc`, git SHA of the code, data release tag, model versions.
- Per compound: wear slope P10/P50/P90.
- Field: the predicted distribution of stop counts (P(1), P(2), P(3+)).
- For a reference car (the field-median pace) and for each driver with a known starting compound: stop-family expected times, green-flag plan, pit windows (P10/P50/P90 laps), SC reaction map summary, and SC option value.
- P(at least one SC), P(at least one VSC).
- Conditions: forecast valid for a dry race. If the race is wet, it is scored as out of scope.

### 9.3 Integrity
- The Action commits the file, tags `forecast-<season>-<round>`, and creates a GitHub Release whose notes contain the file's SHA-256. The commit timestamp and release prove the forecast came before the race.
- Forecast files are **append-only**: CI fails any PR that modifies an existing forecast file.

### 9.4 Scoring `scores/<season>/<round>-<circuit_key>.json`
- Wear slope realized vs interval (hit/miss, absolute error).
- Field stop counts: log score against the forecast distribution (and the baseline log score of the 2022–2025 historical frequency).
- SC/VSC occurrence: Brier score.
- Pit windows: share of top-10 finishers whose stops fell inside the P10–P90 window.
- Remaining-time forecast error at 25/50/75% cutoffs for this race.

## 10. Product

### 10.1 Architecture
```
TracingInsights repos ──► ingest Action (cron) ──► Parquet lake (Release asset)
                                                        │
                                   undercut Python package (models, DP, sim, eval)
                                     │                 │                     │
                                 reports/       forecasts/ + scores/    site-data/ + golden cases
                                     └─────────────────┴─────────────────────┘
                                                        │
                                    static Next.js site on Vercel + TS engine (web worker)
```

### 10.2 Python package and CLI (`undercut`)
```
undercut data build|download
undercut fit priors|pitloss|hazard|traffic
undercut eval [--cutoffs 0.25,0.5,0.75]
undercut forecast <season> <round> [--dry-run]
undercut score <season> <round>
undercut export site|golden
```

### 10.3 Site pages
| Page | Content |
|---|---|
| Home | The replay slider on a famous race as a short loop; the latest forecast and its score; the two headline numbers (remaining-time error at 50%, forecast track record) |
| Race replay | Choose race + driver; scrub laps. Actual stint chart; advisor recommendation at that lap; wear band narrowing as laps accumulate; pit-window band; SC reaction markers; the "why" panel |
| Strategy sandbox | Build a plan (stops, laps, compounds); see the lap trace, finishing-time distribution, gap to the optimal policy, and the probability your plan is fastest. Runs in the browser |
| Degradation explorer | Wear curves by compound and circuit with intervals; 2026 versus 2022–2025; team deviations |
| Track record | Every pre-registered forecast against reality, with scores, in date order |
| Methods / model card | Data, rules, splits, metrics, calibration, limitations, attribution, unofficial disclaimer |

### 10.4 Frontend requirements
- Next.js static export + TypeScript + Tailwind. Charts with visx or Observable Plot.
- The TS engine (`web/lib/engine/`) implements M1's conjugate update, the DP and the simulator, and runs in a web worker.
- Data: `site-data/races/<season>-<round>.json` (precomputed per-lap posteriors and policies), `site-data/params/<season>-<round>.json` (for the sandbox), `site-data/summary.json`, `site-data/deg.json`.
- Loading, empty and error states on every page. WCAG AA contrast, a keyboard-operable slider (arrow keys step laps), good at 375 px width, Lighthouse accessibility ≥ 95.
- **No F1 logos, team liveries, team colors, official imagery or fonts.** Drivers appear as three-letter codes; teams appear in a neutral palette by name. A footer disclaimer: "Unofficial. Not affiliated with Formula 1, the FIA or any team."

### 10.5 Hosting and ops
- Vercel (static), $0. GitHub Actions for CI, ingest, forecast, score and deploy.
- Optional API (v2): FastAPI `/simulate`, `/recommend`, `/replay-state` on a free Hugging Face Space.

## 11. Repository layout

```
undercut/
  CLAUDE.md  SPEC.md  KICKOFF.md  README.md  LICENSE
  pyproject.toml  uv.lock  Makefile
  rules/2022.yaml … 2026.yaml
  data/manifest.json              # pinned source SHAs (lake itself is a Release asset)
  src/undercut/
    ingest/  models/  strategy/  eval/  forecast/  export/  cli.py
  tests/ unit/ data/ golden/ property/
  reports/                        # committed eval outputs (csv, md, png)
  forecasts/<season>/  scores/<season>/
  site-data/                      # generated, committed for deploy (or built in CI)
  web/                            # Next.js app; web/lib/engine = TS engine
  docs/ model_card.md data_card.md worklog.md decisions.md
  scripts/gates/phase1.py … phase5.py   # executable acceptance gates
  .claude/agents/  .claude/settings.json # subagent definitions (pinned models), permissions
  .github/workflows/ ci.yml ingest.yml forecast.yml score.yml deploy.yml
  .github/dependabot.yml  .pre-commit-config.yaml
```

## 12. Engineering standards
- Python 3.12, uv, ruff, mypy (strict for `models/` and `strategy/`), pytest, hypothesis, pandera.
- TypeScript strict mode, eslint, vitest.
- Coverage ≥ 80% for `models/` and `strategy/`.
- `make all` from a clean clone regenerates `reports/` identically (excluding timestamps).
- Fixed seeds everywhere (`UNDERCUT_SEED`, default 2026).
- Gates: CI runs `make gate-<N>` for every phase passed so far, so a later change can't break an earlier phase.
- pre-commit runs ruff (format and lint) and a check that no file over 1 MB is added.
- GitHub Actions: third-party actions pinned by commit SHA, least-privilege `permissions:` per workflow, `contents: write` only for the forecast and score jobs, and Dependabot for actions and Python dependencies.
- Conventional commits (`feat:`, `fix:`, `test:` …) that reference SPEC sections.
- Structured logging (`logging` with JSON in CI); no `print` in library code.
- `docs/decisions.md`: a short entry per non-obvious decision (what, why, alternatives).
- `docs/worklog.md`: a dated entry per session (done / failed / unverified).

## 13. Risks

| Risk | Mitigation |
|---|---|
| A public forecast is badly wrong | Expected. Score it and explain it in the error gallery; never edit it |
| Wet or red-flagged target race | Scored as out of scope or flagged; the file records the conditions |
| TracingInsights format change or outage | Pinned SHAs, pandera contracts, FastF1 fallback on a local machine |
| 2026 energy-management noise | Era term, wider priors, error gallery |
| Overclaiming | Counterfactuals always labelled as model estimates with ranges; limitations section |
| Agent drift from the spec | Acceptance criteria in §8.3; PR template requires spec references |

## 14. Legal and attribution
- Unofficial, non-commercial, not affiliated with Formula 1, the FIA, Pirelli or any team. F1 names and marks belong to their owners.
- Data credit: TracingInsights (Apache-2.0), FastF1 (MIT), OpenF1 (CC BY-NC-SA 4.0) if used.
- No official imagery; never download `images/` folders from the data repos.
- No betting framing.

## 15. Milestones and gates

Each phase ends with an executable gate (`make gate-<N>`, in `scripts/gates/phase<N>.py`). It prints one `PASS`/`FAIL` line per check and a final `GATE <N>: PASS|FAIL` line, and exits non-zero on failure. Gates are written **before** the phase's implementation, reviewed by the owner, and run in CI for every phase passed so far. Changing a gate requires an entry in `docs/decisions.md`. The checks for each gate are listed in KICKOFF.md.

| Gate | Covers | Target (updated Dec 1, 2026) |
|---|---|---|
| 1 Foundation + data | §5, §11, §12 | Dec 2 |
| 2 Models, strategy, eval | §6, §7 (excluding TS parity), §8 | Dec 3 |
| 3 Forecast pipeline | §9 | Dec 4 (Abu Dhabi go/no-go) |
| 4 Web app | §7.4 #7, §10 | Dec 10 |
| 5 Release | §8.4–8.5, §13, §14, reproducibility | Dec 13 |

Cut order if behind: optional API → M1b → degradation explorer → team deviations b_{k,c}. **Never cut** evaluation, pre-registration integrity, or parity tests.

## 16. Sources (verified 2026-11-11)
- OpenF1: https://openf1.org/ (coverage, limits, license)
- TracingInsights data: https://github.com/TracingInsights/2025, https://github.com/TracingInsights/2026
- FastF1: https://github.com/theOehrly/Fast-F1
- F1 StratLab models: https://huggingface.co/VforVitorio/f1-strategy-models
- TUM race-simulation: https://github.com/TUMFTM/race-simulation
- Aguad & Thraves (EJOR 2024): https://econpapers.repec.org/RePEc:eee:ejores:v:319:y:2024:i:3:p:908-919
- Avella et al. (2026): https://optimization-online.org/2026/02/a-simulation-framework-for-formula-1-race-strategy-based-on-pit-stop-optimization/
- Monaco rule removed for 2026: https://www.motorsport.com/f1/news/monaco-scraps-mandatory-two-stop-rule-for-2026-/10801049/
- 2026 two-compound rule: https://www.mercedesamgf1.com/news/what-are-the-tyre-options-for-the-2026-japanese-gp
- 2026 calendar: https://api.fia.com/news/fia-and-formula-1-announce-2026-calendar
- 2026 sprint venues: https://www.crash.net/f1/news/1081903/1/confirmed-six-f1-venues-holding-sprint-races-2026
- Qatar and Abu Dhabi confirmed: https://gulfnews.com/sport/formula-one-confirms-qatar-and-abu-dhabi-grands-prix-to-close-2026-season-as-planned-1.500698952
