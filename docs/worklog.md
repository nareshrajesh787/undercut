# Worklog

## 2026-12-01: Phase 1 foundation and data

**Done**
- Scaffold per SPEC §11-12: `pyproject.toml`, uv lock, Makefile, pre-commit, Dependabot, `ci.yml` (SHA-pinned actions, `contents: read`), `.claude/` settings and subagents, `rules/2022-2026.yaml`.
- `src/undercut/ingest/`: pinned sparse fetch, parsers, cleaning rules, six-table build, pandera contracts. `make data` builds in seconds from cached checkouts.
- Tests written first for cleaning and parsing: unit, data-contract and rules tests.
- Reference counts: see `reports/data_counts.csv`.

**Failed / fixed along the way**
- First `ruff format .` reformatted `scripts/gates/phase1.py`. Reverted immediately and excluded the gates from ruff (see decisions).
- CI's first run failed gate check 1.01: git does not track empty directories, so `tests/golden/` and `tests/property/` were missing in a clean clone. Fixed with `.gitkeep` files; CI then passed.
- First lake build failed contracts: rows with no driver, red-flag pit-stop losses, negative `lap_start_s`.

**Unverified**
- FastF1 spot checks (local machine only, SPEC §5.1) are not done.
- Rule `source_url`s are listing pages, not article-level citations.

## 2026-12-01: Phase 2 models (branch feat/phase2-models)

**Done**
- `src/undercut/models/`: M0, M0b, M1 (exact conjugate update), `build_priors` (earlier races only, conformal factors), M2 pit loss, M3 hazard plus constant baselines, `registry.py` entry points. Tests first in `tests/unit/test_models_*.py` (6 `*leakage*` tests; synthetic lake).
- Local check on the real lake, dry 2024-2026 races (my own harness, not the gate; not yet in `reports/`): median lap RMSE at 50%: M0 1.582, M0b 0.852, M1 0.811; at 75%: M0b 0.859, M1 0.767. M1 median remaining-time error at 50%: 9.17 s. M1 pooled 80% coverage 0.796 (raw 0.635).

**Failed / fixed**
- First M3 lost to the constant baseline on 2026 (lap-1 spike with 1 of 22 lap-1 SCs). Raised the same-season weight, decayed lap-1 history by season, and defined the baselines explicitly (see decisions).

**Unverified**
- Official numbers come from `make eval` (eval-agent). Gate 2.17-2.20 not yet run end to end. M2 error and M4/M1b not evaluated or built.

## 2026-12-01 session: Phase 3

- Done: `undercut forecast` and `undercut score` (`src/undercut/forecast/`), append-only CI guard and tests, ingest/forecast/score workflows with generated schedules, gate 3 passes offline (16/19; 3 online checks skipped).
- Failed or changed: first forecast used all practice laps and gave implausible wear slopes (0.2-0.5 s/lap); restricted to long runs.
- Unverified: the online replay (gate checks 3.17-3.19) needs the workflows on `main`, then dispatching forecast and score for 2025 round 24; live ingest/forecast path; Abu Dhabi 2026 schedule.
- Update (same day): after merging, dispatched forecast.yml then score.yml for 2025 round 24 (dry run). Both succeeded; tag `forecast-2025-24`, release with SHA-256, score on `forecast-data`. `make gate-3` prints `GATE 3: PASS` (19/19). Still unverified: the live ingest/forecast path and the Abu Dhabi 2026 schedule.

## 2026-12-01 session: Phase 4

- Done: `undercut export golden|site`; web app (Next.js static export, 6 pages) and TS engine (dp, sim, conjugate) in a web worker; 50 DP + 12 conjugate parity tests; gate 4 passes locally 13/13 (Lighthouse accessibility 100 on all pages).
- Unverified: CI web job on GitHub runners; Vercel deployment.
- Gaps: sandbox has no tyre-cliff term (params export lacks it); no team deviations on the degradation page; simulator parity is statistical, not bit-level; no eslint.
- Vercel (Hobby plan): project `undercut` on the owner's team, root directory `web`, Node 24, `pnpm install --frozen-lockfile`, connected to the GitHub repo, so merges to `main` deploy. First production deploy checked: all six pages and `site-data/*.json` return 200 at https://undercut-inky.vercel.app. Not yet verified: a git-triggered deploy (first merge to `main` after this); Lighthouse/Playwright against the live URL.

## 2026-12-01 session: Phase 5

- Done: error gallery (`reports/error_gallery.*`), README (result up front, mermaid architecture, demo GIF, limitations, attribution), model card, `make site`, two web design passes (interactive undercut hero, per-page colour, new type). A fresh clone ran `make all` to exit 0 with `reports/`, `site-data/` and golden cases byte-identical.
- Unverified: gate 5 end to end (run after the `v1.0.0` tag exists), live forecasts for an upcoming race (see docs/decisions.md, Abu Dhabi go/no-go), touch-drag of the sandbox timeline.

## 2026-12-23 session: demo video

- Done: narrated walkthrough of the live site at `docs/demo.mp4` (1:55, 1920x1080, synthetic voice, captions), linked from the README.
- Failed: `make gate-5` passes 11/13 on `main` at f4c4988. 5.10 and 5.11 fail on last-digit floating-point differences when results are regenerated; being fixed separately.
- Unverified: the audio has not been listened to. In the replay scene, the green-flag versus safety-car pit advice and the negative soft-tyre wear estimate have not been checked.

## 2026-12-23 session: gate 5 byte stability (SPEC §12)

- Done: `make gate-5` on 2026-12-22 failed 5.10 (one CSV value) and 5.11 (golden rewritten). Cause: Accelerate changed with the macOS 27.2.1 update on Dec 14. Outputs are now rounded in `eval/` and `export/golden.py`, and `forecast/score.py` rounds its remaining-time error the same way (docs/decisions.md); reports and golden cases regenerated; `tests/unit/test_writer_determinism.py` added. `site-data/` unchanged.
- Checked: Accelerate and OpenBLAS numpy write identical `reports/` and golden files. `make test`, `make lint` and `cd web && pnpm test` pass. `make gate-5` prints `GATE 5: PASS` (13/13) at commit 265e6f7, run in a clean git worktree; gate 3 runs `--offline` inside it, so its three online checks were not run.
- Failed on the way: rounding only `reports/` broke gate 3.10 (the score job is compared with it to 1e-6).
- Unverified: byte stability on Linux or another macOS version (only the OpenBLAS build above stood in for another BLAS).
- Then: after merging `main` (#36), `make gate-5` at 0f4cb6b failed 5.06 only (12/13), a false match on the bytes of `docs/demo.mp4`. The owner chose to move the video to a release (#38). With #38 merged in, `make gate-5` prints `GATE 5: PASS` (13/13) at 7b3b869; gate 3 ran `--offline` inside it.

## 2026-12-23 session: demo video moved to a release

- Done: the walkthrough is now an asset on the `demo-video` release; `docs/demo.mp4` is removed and the README links the release.
- Failed: the committed video tripped gate check 5.06, which reads every file under `docs/` as text.
- Unverified: the audio has not been listened to. The video is still in git history.
