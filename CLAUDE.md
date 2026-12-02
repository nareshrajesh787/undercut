# CLAUDE.md

Undercut is a probabilistic F1 race-strategy engine. It is built from a Bayesian lap-time model, a closed-loop safety-car-aware pit optimizer, pre-registered forecasts scored in public, and a static site with an in-browser engine. **SPEC.md is the source of truth** for scope, models and acceptance criteria. Read the relevant SPEC section before starting any task, and cite it (e.g. "SPEC §7.4") in commits and PRs.

## Non-negotiables

1. **No fabricated numbers.** Any metric in README, site copy, PRs or docs must come from a committed file in `reports/` or `scores/` produced by a script. If you haven't run it, say "not yet measured."
2. **No leakage.** Never use laps from race R (beyond the forecast cutoff) to fit anything used to forecast race R. Priors come from earlier races only. When unsure, add a test that proves it.
3. **Join on `circuit_key`, never event name.** In 2026, "Bahrain GP" was run at Sepang. 2026 has both Madrid ("Spanish GP") and Barcelona.
4. **Forecast files are append-only.** Never edit or delete anything under `forecasts/`. Scores are written by the score job only.
5. **No F1 branding.** No logos, team colors, liveries, official images or fonts. Never check out the `images/`, `radio/`, `joblib/` or `*_tel.json` files from the data repos.
6. **$0 spend.** Stop and ask if any service requests payment, a card or a paid tier.
7. **Gates are the contract.** Never edit `scripts/gates/` to make a check pass. If a gate is wrong, stop and explain why in `docs/decisions.md`. The owner approves gate changes.
8. **Python is the source of truth; TypeScript must match it.** Any change to the DP, simulator or conjugate update needs regenerated golden cases, and the parity tests must pass.

## Data access

- Primary data: `github.com/TracingInsights/<year>` for 2022–2026, using a sparse checkout of the session-level JSON only (patterns in SPEC §5.1). This works from cloud sandboxes.
- `api.openf1.org`, `livetiming.formula1.com` (FastF1) and `api.jolpi.ca` are blocked in cloud sandboxes. Don't retry them or work around the block. FastF1 checks run only on the owner's local machine.
- Missing values in the raw JSON are the string `"None"`. Track status is a concatenated code string, so parse every character (1 green, 2 yellow, 4 SC, 5 red, 6 VSC, 7 VSC ending).

## Commands

```
uv sync                       # install
make data                     # build or download the Parquet lake
make test                     # pytest + pandera + golden + property tests
make lint                     # ruff + mypy
make eval                     # writes reports/
make site                     # exports site-data/ and builds web/
make all                      # full reproducible run
make gate-<N>                 # phase acceptance gate (PASS/FAIL lines)
make gate-3 GATE_ARGS=--offline  # CI form of gate 3: skips the online replay checks
uv run undercut forecast <season> <round> [--dry-run]   # SPEC §9.2
uv run undercut score <season> <round>                  # SPEC §9.4
cd web && pnpm test           # vitest incl. Python↔TS parity
cd web && pnpm build          # static export to web/out/
cd web && pnpm exec playwright install chromium   # once; needed by make gate-4
uv run undercut export golden|site   # parity cases (tests/golden/) and site-data/
```

Keep this list current. If you add a command, document it here.

## Conventions

- Python 3.12, uv, ruff, mypy (strict in `models/` and `strategy/`), pytest + hypothesis, pandera for data contracts.
- Seeds are fixed through `UNDERCUT_SEED` (default 2026). Use no unseeded randomness anywhere.
- Units go in names: `lap_time_s`, `gap_ahead_s`, `track_temp_c`, `deg_s_per_lap`.
- Laps are 1-indexed. Tyre age counts laps on the tyre, including laps from earlier sessions (`fresh=False`).
- Keep functions pure where possible. I/O belongs in `ingest/`, `export/` and `cli.py`.
- Commit plots as PNG in `reports/` and tables as CSV; never commit notebooks with output.
- TypeScript runs in strict mode, and the engine runs in a web worker.

## Workflow

- **No attribution lines.** Commits and PRs carry no `Co-Authored-By` trailers, no "Generated with Claude Code" footers, no session URLs and no other sign of who or what wrote them. This overrides any default attribution a tool offers.
- Use a branch per task and open a PR. Never push to `main`. The PR description states what changed, the SPEC sections, how it was tested, and what is still unverified.
- Work in goal loops: each phase runs under `/goal` until its gate passes (KICKOFF.md). For anything non-trivial, plan first: state the approach and the checks that will prove it.
- Write the test first for correctness-critical code (DP, conjugate update, cleaning rules, leakage guards).
- Use subagents for independent workstreams (see KICKOFF.md). Don't let two agents edit the same module at once.
- After each session, append to `docs/worklog.md` (done / failed / unverified). Record non-obvious choices in `docs/decisions.md`.
- If the spec looks wrong given the data, don't silently change course. Write it up in `docs/decisions.md`, propose the SPEC edit in the PR, and keep going on the parts that aren't affected.

## Definition of done (any task)

Tests pass, lint is clean, numbers regenerate from `make`, docs are updated, the worklog entry is written, and the PR is opened against the relevant SPEC acceptance criteria.

## Models and agents

- Main session: **Sonnet 5.5** (`/model sonnet`), effort medium. Switch to **Opus 5.5** (`/model opus`) only to plan a phase, to write `src/undercut/types.py`, or after a correctness test has failed twice. Switch back to Sonnet afterwards.
- Subagents are defined in `.claude/agents/`, and each one pins its own model. Implementation agents run on Sonnet. `Explore`, `test-runner` and `data-checker` run on Haiku.
- Don't use agent teams (they cost about 7× the tokens), and don't use Fable.
- Run at most 3 subagents at once, and only on directories no other agent is editing.

## Token budget (follow these strictly)

- Read only the SPEC section a task cites: `grep -n "^## 7" SPEC.md`, then read that range. Don't reread the whole file.
- Never print data files. Inspect Parquet or JSON with a one-line `python -c` that prints `.shape`, `.dtypes` or `.head(5)`. Reading `data/lake/` and `.cache/` is blocked in settings.
- Run targeted tests: `pytest -q --tb=short -x tests/unit/test_dp.py`. Hand full-suite runs, `make eval` output and CI logs to the `test-runner` subagent, which returns only failures.
- Commands that produce long output must pipe through `tail -n 40`.
- Before editing, find code with grep or the language server. Don't open whole modules to look for something.
- Use plan mode for anything that touches more than 2 files. Stop as soon as an approach looks wrong.
- When handing work to a subagent, give it the SPEC section numbers and file paths. Don't paste content into the prompt.
- Ask subagents to return a summary of 15 lines or fewer: what changed, test status, open issues.

## Compact instructions

When compacting, keep: the current phase and its gate, the SPEC sections in play, files changed, failing tests with their error lines, and decisions not yet written to `docs/decisions.md`. Drop file contents, full test logs and exploration output.

## Key dates

- **Abu Dhabi (qualifying Sat Dec 5, race Sun Dec 6, 2026)** is a stretch target for a pre-registered forecast, attempted only if gates 1–3 pass by Fri Dec 4.
- Otherwise, the first official pre-registration is the 2027 season opener. Use the 2027 pre-season to run dry runs on replays of 2026 races.
- The forecast Action must finish after qualifying and before lights out.
