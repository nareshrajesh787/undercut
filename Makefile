.PHONY: install data test lint eval site all gate-1 gate-2 gate-3 gate-4 gate-5

install:
	uv sync

data:
	uv run undercut data

test:
	uv run pytest -q --tb=short

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

eval:
	uv run undercut eval

site:
	uv run undercut export site
	cd web && pnpm install --frozen-lockfile && pnpm build

all: data test lint eval site

# Phase acceptance gates (KICKOFF; SPEC §15). Owner-owned: do not edit scripts/gates/ to pass.
# GATE_ARGS=--no-build reuses the existing lake for fast iteration (never prints PASS).
gate-1:
	uv run python scripts/gates/phase1.py $(GATE_ARGS)

gate-2:
	uv run python scripts/gates/phase2.py $(GATE_ARGS)

# GATE_ARGS=--offline skips the online replay checks (CI); prints OFFLINE PASS, never PASS.
gate-3:
	uv run python scripts/gates/phase3.py $(GATE_ARGS)

# Needs node + pnpm and `cd web && pnpm exec playwright install chromium`.
gate-4:
	uv run python scripts/gates/phase4.py $(GATE_ARGS)

# Full gate needs network, node, pnpm and a clean tree. --no-clone / --offline never print PASS.
gate-5:
	uv run python scripts/gates/phase5.py $(GATE_ARGS)
