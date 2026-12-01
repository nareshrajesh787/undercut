.PHONY: gate-1

# Phase acceptance gates (KICKOFF; SPEC §15). Owner-owned: do not edit scripts/gates/ to pass.
# GATE_ARGS=--no-build reuses the existing lake for fast iteration (never prints PASS).
gate-1:
	uv run python scripts/gates/phase1.py $(GATE_ARGS)
