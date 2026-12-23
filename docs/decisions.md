# Decisions

Short entries for non-obvious choices: what, why, alternatives.

## 2026-12-01: CI-green is enforced by branch protection, not by gate 1

**What:** Removed check 1.08 ("CI green on HEAD") from `scripts/gates/phase1.py`. Requiring green CI before merging is enforced by branch protection on `main`. Check IDs stay stable, so 1.08 is unused.

**Why:** The gate runs inside CI, so a gate check that asks whether CI is green is circular. The gate must also not call the network, and check 1.08 queried the GitHub API through `gh`.

**Alternatives:** Keep the check and skip it inside CI. Rejected because the gate would still call the network and would behave differently locally than in CI.

**Approved by:** owner.

## 2026-12-01: ruff skips `scripts/gates/`

**What:** `extend-exclude = ["scripts/gates"]` and `force-exclude = true` in `pyproject.toml`.
**Why:** CLAUDE.md #7 forbids editing the gates, and `make lint` would otherwise demand reformatting them and flag the `print` calls that the gate needs for its PASS/FAIL lines. `force-exclude` also covers pre-commit, which passes filenames explicitly. Owner: confirm you are happy with the gates being outside ruff.

## 2026-12-01: round = rank of race start time

**What:** `round` is the 1-indexed rank of the race start time within a season, over races actually held.
**Why:** `LayoutRound` in `corners.json` repeats within a season (3, 8 and 11 recur) and is `None` for the 2026 "Bahrain" and "Spanish" events. Keys are always `(season, round, circuit_key)`, and joins use `circuit_key` (CLAUDE.md #3).
**Alternatives:** official calendar round numbers need an external source, and the sandbox blocks the APIs that provide them.

## 2026-12-01: sessions beyond the race

**What:** The lake includes Sprint, Qualifying and Practice laps, cleaned with the same rules, with `circuit_key` taken from the event's Race folder.
**Why:** SPEC §5.3 lists `session_type` in `laps`, and earlier sessions can serve as priors. Reference counts use Race sessions only.

## 2026-12-01: dropped and excluded rows

- Rows with no driver (130 rows, 2023 Hungary Practice 1) are dropped: they cannot be keyed.
- A lap with no lap time gets `exclude_reason = slow_outlier`, since SPEC §5.4 has no reason for it. Propose a SPEC edit if you want a dedicated reason.
- Pit stops are dropped when the in-lap or out-lap is over 3 times the driver's clean median, or has a red-flag code. These are stoppages, not stops, and they produced losses over 2,000 s in the first build.
- `lap_start_s` can be slightly negative (laps that began before the session clock), so the contract allows it.

## 2026-12-01: street circuits and rule sources

- `street_circuit` is a fixed set of `circuit_key`s: Monte Carlo, Singapore, Baku, Jeddah, Miami, Las Vegas. SPEC §5.3 names the flag but not its definition. Madring and Melbourne are not flagged.
- Rule `source_url`s point at stable listing pages (FIA Formula 1 regulations index, the Pirelli F1 tyre range page, and the 2025 Monaco GP page). They returned HTTP 200 on 2026-12-01. They are not article-level citations. Replace them with direct regulation PDFs if you want tighter sourcing.

## 2026-12-01: Python 3.12 pinned

**What:** `.python-version` is 3.12, per CLAUDE.md. `uv.lock` is committed.

## 2026-12-01: SPEC 7.4 #4 read as monotonicity of the SC option value (needs owner review)

The pointwise reading (at a fixed state, Q_stay - Q_pit under SC rises with the entry hazard) is false under the types.py semantics: a higher hazard makes a later, cheaper stop more likely, so staying out gets more attractive. Measured on make_problem(30, 30, scale, seed): the advantage fell for 40-60% of states between scales 0 and 8, and the set of pit-under-SC states shrank. Longer SCs (lower sc_exit) shrink it too. test_spec74_4 therefore asserts that the SC option value (open-loop minus closed-loop time) never falls as the entry hazards are scaled up. Proposed SPEC edit: replace #4 with that statement, or state the intended pointwise quantity precisely.

The simulator uses uniforms stratified within each previous-state group. This is unbiased and lowers the sd of the 10,000-scenario mean from about 1.4 s to 0.05 s, which the 0.5 s consistency check (#5) needs because race-time sd is about 143 s on the gate problem.
## 2026-12-01: models (SPEC §6) design choices

- **Race order** is `(season, round)` (round = rank of start time). Every prior, hazard, pit-loss and calibration input goes through `models._index.earlier_races`, which never returns the target or later races.
- **M1 simplifications.** Traffic (M4) and cliff terms are not fit: `gap_ahead_s` is accepted and ignored, and `kappa/knee` default to zero unless `Priors` supplies them. Team deviations `b_{k,c}` are fit in-race (N(0, 0.015^2)) and are not in `Priors`; predict rows carry no team, so the driver-to-team map comes from the training laps.
- **Data-derived constants** (`mu0_s` = mean training lap, `ref_temp_c`, `sigma_s` = blend of prior sigma and in-race residual rms) are fixed at fit time and kept through `update`, so sequential updates equal the batch fit exactly. `get_lap_model` can pin them.
- **Priors**: per-race weak-prior fits aggregated with weights (same `circuit_key` x3; for 2026 targets 2026 races x4), pairwise-valid covariance, phi fixed at N(-0.055, 0.005^2), 2026 era variance factor `1 + 1/(1 + n_2026_races)` on delta/beta.
- **Conformal**: split-conformal width multipliers (50% and 80% separately) from M1 standardized residuals on the latest 40 earlier races, per cutoff fraction. They travel in `ModelPriors` (a `Priors` subclass in `models/core.py`, also carrying `total_laps`), so `LapModel.fit(train, priors)` needs no new argument. M1/M0b also return `lo80_raw_s/hi80_raw_s` (uncalibrated) after `FORECAST_COLUMNS`.
- **M2 definitions.** `pit_stops.loss_s` under SC/VSC is a whole-lap loss (median about 80 s for SC) while `circuits.pit_loss_ref_sc` is about 14 s. M2 shifts each reference by the global empirical-minus-reference gap for that state before blending. The strategy engine must not add `slowdown_s` on top of an M2 SC/VSC median without deciding which definition it wants. Owner: confirm.
- **M3 baselines.** `constant` pools all earlier races equally (one flat rate per type, lap 1 included). `constant_recent` gives the target's own season M3's weight. On 2026 (22 races, pooled SC+VSC log-loss per at-risk lap) M3 is 0.09146, `constant` 0.09203, `constant_recent` 0.09090: M3 beats `constant` but NOT `constant_recent`. 2025 and 2024 M3 wins against both. Gate check 2.20 passes only against `constant`; the eval must report both.

## 2026-12-01: forecasts cover every later lap, not only clean ones

**What:** `forecast_race` predicts every lap after the cutoff that has a compound and tyre age. Scoring joins to the lake's clean target laps afterwards.
**Why:** whether a future lap is clean depends on the future (slow-outlier median), so choosing forecast rows by it leaks. The gate's perturbation check (2.06) caught this.
**Also:** a race-cutoff with no clean training laps (e.g. the 2025 Miami wet start at 25%) yields an empty forecast and a row with `n_laps = 0`.

## 2026-12-01: Phase 3 gate choices

- **Offline mode.** The replay checks (3.17-3.19) need `gh` and `git fetch`. CI runs `make gate-3 GATE_ARGS=--offline`, which skips them and prints `GATE 3: OFFLINE PASS`. Only a local online run can print `GATE 3: PASS`. This keeps the rule that the gate in CI does not call the network.
- **Exact schemas.** SPEC §9.2 and §9.4 list contents, not field names. The gate fixes the field names (see its docstring) and requires exact key sets.
- **Score definitions** the gate recomputes: classified = completed >= 90% of laps; stop categories <= 1, 2, >= 3; baseline = category frequency over earlier dry 2022-2025 races; top 10 = classified with last-lap position <= 10; a driver is inside the windows only if their stop count matches and every stop is inside its P10-P90.
- **Schedules.** "Keyed to the session times in sessions" means: every race of the latest season in the lake gets a forecast run in [-23 h, -1 h], an ingest run in [+1 h, +4 h] and a score run in [+3 h, +30 h] of the race start, and no workflow fires more than 4 times per race per year. Races not yet in the lake (2026 Abu Dhabi) are not checked; the owner enables that schedule at the Dec 4 go/no-go.
- **`contents: write`** is allowed for ingest as well as forecast and score, because ingest uploads the lake as a Release asset (SPEC §10.1). SPEC §12 names only forecast and score; propose adding ingest.
- **Open for the implementer:** branch protection requires PRs, so the forecast and score Actions cannot push to `main` with `GITHUB_TOKEN`. The gate only needs the forecast at its tag and the score on any origin branch. Choose between a `forecasts` branch, a bot PR, or a ruleset bypass, and record it here.

## 2026-12-01: Phase 3 forecast pipeline

- **Inputs.** A forecast uses only earlier races (priors, M3 hazards, M2 pit loss, neutralization slowdowns, stop-count history, the lap-time level) and this weekend's practice and qualifying laps. Gate check 3.04 deletes the race and everything later from the lake and requires an identical forecast.
- **Practice.** Only long runs (>= 6 consecutive clean laps on one stint, laps slower than the run median by more than 3 robust sds trimmed, SPEC §9.1) update M1, with the lap index zeroed because fuel load in practice is not the race's. Using all clean practice laps gave wear slopes of 0.2-0.5 s/lap, far above anything earlier races show, so they were rejected.
- **Lap-time model for the DP.** `level + delta_c + beta_c * age + phi * (lap - (N+1)/2)`, with M1 posterior draws for `delta`, `beta`, `phi` and `level` the median clean lap of the latest earlier race at the circuit. Driver pace offsets only shift expected times (a constant per car does not change the optimal plan), so all drivers with the same starting compound share one set of DP solves. No team-specific wear and no traffic.
- **Stop counts.** The distribution comes from 48 posterior draws of the wear parameters through the DP, smoothed with 10 pseudo-counts of the 2022-2025 historical frequency. Pit windows are the P10/P50/P90 of the k-th stop lap across draws. This reflects wear uncertainty only, not safety cars, strategy variety or traffic.
- **Starting tyre.** The compound of each driver's fastest qualifying lap. The lake has no grid or tyre-set table, so this is an approximation.
- **Pit loss in the DP** follows the Phase 2 decision: `pit_loss_s[SC or VSC] = M2 median - slowdown_s`, with `slowdown_s` the median extra seconds of neutralized laps over the race's green median in earlier races (fallback 35 s SC, 14 s VSC).
- **Publishing past branch protection.** Forecast and score workflows commit to a `forecast-data` branch (created from `main` on first use), tag `forecast-<season>-<round>` on that commit and create a Release whose notes carry the file's SHA-256. Neither touches `main`; a later PR can sync the files. Tags are never moved: a second run for the same race fails at `git push` of the tag. Dry runs are marked as prereleases.
- **Live data.** Live (non-dry-run) forecasts and scores download the `lake-latest` Release asset that `ingest.yml` publishes after moving the pins to the head of each season repo (workspace only; not committed). Dry runs use the pinned manifest. **Unverified:** the live path, and `pick.py`, which finds the next race through `sessions`, so a race only appears once TracingInsights has published it. For Abu Dhabi 2026 the owner may have to dispatch the forecast by hand with season and round.
- **Schedules** come from `scripts/ci/gen_workflows.py` for the 22 races in the lake: ingest at start - 21.5 h and start + 2 h, forecast at start - 20.5 h (about 1 h after qualifying), score at start + 6 h. **Abu Dhabi 2026 is not scheduled**; the owner enables it at the Dec 4 go/no-go by regenerating once the race exists in the lake or adding crons by hand.
- **Score definitions** follow the gate docstring. The realized wear slope is least squares with a fixed effect per driver and compound, a common lap-number term and one age slope per compound; a compound with fewer than 40 clean laps or an age range under 6 laps gets null.
- **Replay result, not tuned.** The 2025 Abu Dhabi replay put 2 of the top 10 finishers inside their pit windows. The windows are narrow because they reflect only wear-parameter uncertainty. No parameter was adjusted after seeing this score.
## 2026-12-01: Phase 2 decisions (taken by the agent on the owner's instruction to use judgement; revert in review if you disagree)

- **SPEC §7.4 #4 reworded** (see the SPEC diff in this PR). The literal claim is false under the `types.py` semantics: a higher entry hazard makes staying out more valuable, because a cheaper later stop stays available, and 40-60% of states flip. The tested claim is that the SC option value never falls as the hazards scale up.
- **M3 baseline:** M3 beats the plain constant rate on 2026 (0.09146 vs 0.09203 pooled log-loss) but not `constant_recent`, which weights the target's own season (0.09090). §8.3 says only "constant rate", so the gate stays as written. Do not claim M3 beats every baseline. On 2024 and 2025 it beats both. Revisit once more 2026 races are in.
- **Pit loss in the DP:** `DPProblem.pit_loss_s[s]` is the incremental loss over a green-flag stop on top of the lap cost and `slowdown_s[s]`. M2's lake-derived whole-lap loss (about 80 s under SC) already contains the neutralized-lap slowdown, so the adapter that builds a `DPProblem` from M2 must set `pit_loss_s[SC] = M2 median - slowdown_s[SC]` (likewise for VSC). It is not built yet (Phase 3/4); the DP itself is unchanged.
- **ruff skips `scripts/gates/`:** kept. Gates stay byte-for-byte as the owner approves them.

## 2026-12-01: Abu Dhabi 2026 pre-registration: provisional no-go

**What:** the Abu Dhabi schedule is not enabled. Gates 1-3 pass (the KICKOFF go/no-go condition), but a live forecast for a race that has not happened cannot run today. Decision stands unless the checks below pass on Fri Dec 4.

**Why:** the lake only has events with Race laps (`ingest/build.py` skips an event without `Race/session_laptimes.json`), and a forecast reads its race's row from `sessions` (total laps, start time, circuit). Before lights out the race has neither. What is verified today: `ingest.yml` runs, moves the pins and publishes `lake-latest` (4.1 MB); that lake matches the pinned one (546 session rows, 22 races in 2026) because nothing newer exists; a forecast on the downloaded lake works (2026 round 22 as a dry run). Not verified: whether TracingInsights publishes a weekend's practice and qualifying laps before the race, and under what folder names.

**Go/no-go checks, Fri Dec 4 after FP1 (and again Sat after qualifying):**
1. Run `ingest.yml`, then check the raw 2026 Abu Dhabi folder: `Practice 1`/`Qualifying` laps present?
2. If yes, build the upcoming weekend into the lake: for an event with no Race laps, take circuit metadata from a session folder, read start time and lap count from a small checked-in calendar entry, add its practice and qualifying rows and one `Race` row with no laps, and keep it out of `make eval` (the eval and gate 2 count races with laps). The forecast code needs no change after that. Estimated half a day including a test that hides a past race's Race folder and forecasts it.
3. Add the three crons for Dec 5-6 (forecast about Sat 16:30 UTC, ingest Sat 15:30 UTC and Sun 15:00 UTC, score Sun 19:00 UTC, assuming a 13:00 UTC start, which is unverified) with `scripts/ci/gen_workflows.py` or by hand.
4. Dispatch a rehearsal as `dry_run=true` for a completed 2026 race on the live lake, and read the output before trusting the schedule.

**If any step fails by Sat midday, skip:** the first official pre-registration is then the 2027 opener (CLAUDE.md, key dates), with the 2027 pre-season for dry runs.

**Forecast quality is not a reason to skip.** A badly wrong public forecast is expected and is scored, never edited (SPEC §13). The 2025 Abu Dhabi replay put 2 of the top 10 inside their windows; that number is in the worklog and was not tuned.

## 2026-12-23: round BLAS-dependent outputs before writing them

**What:** `make eval` CSVs are rounded to 9 decimals and then 5 (was 6). The score job rounds `remaining_time_error_s` with the same function (`eval.metrics.round_metric`), because gate 3.10 compares it with `reports/` to within 1e-6; published scores are not touched. Golden DP expected values, conjugate posteriors and the generated `prior_cov` are rounded to 9 decimals.

**Why:** numpy's macOS arm64 wheel uses Apple's Accelerate, which ships with the OS. The committed files were written before this machine moved from macOS 26.2 to 27.2.1 (Dec 14), and the last digits of solves and matrix products no longer matched. Measured between Accelerate (27.2.1) and an OpenBLAS build of numpy 2.5.5: unrounded M1 `remaining_time_medae_s` differs by up to 8e-8 s, golden DP values by about 2e-13 and conjugate values by about 2e-15. After this change both write identical `reports/` and golden files.

**Limits:** rounding makes a flip unlikely, not impossible: a value can still land within the noise of a rounding boundary. If gate 5.10 fails again on one last digit, this is the first thing to check. 4 or fewer decimals is ruled out without a gate change: gate 2 recomputes M0 and compares with `np.isclose(atol=1e-6)` and the default `rtol=1e-5`.

**Alternatives:** pin numpy to OpenBLAS (uv has no clean way to pick between two wheels for the same platform); make M1 better conditioned (changes the model and its published numbers).

## 2026-12-23: gate 5.06 fails on `docs/demo.mp4` (open, needs the owner)

**What:** since `docs/demo.mp4` landed on `main` (#36), gate 5.06 reports `betting language in: ['docs/demo.mp4']`. The check decodes every tracked file under `docs/` as text, and the compressed video bytes happen to match its word pattern 7 times (for example `beT` between unreadable bytes). `docs/demo.gif` is read the same way and passes only by chance.

**Proposed gate change (not made; CLAUDE.md #7):** in `c_legal`, skip files that are not text, for example those containing a NUL byte, or check only `.md` files under `docs/`. The betting rule then still covers every written page; it does not check speech or captions inside a video either way.

**Alternative without a gate change:** publish the video as a release asset, remove it from `docs/` and point the README link there.
