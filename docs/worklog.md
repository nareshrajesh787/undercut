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
