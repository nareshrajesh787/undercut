"""Guardrails on what is fetched (SPEC §5.1; CLAUDE.md non-negotiable #5)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from undercut.ingest.fetch import FORBIDDEN_MARKERS, SPARSE_PATTERNS

ROOT = Path(__file__).resolve().parents[2]


def test_sparse_patterns_match_spec_exactly() -> None:
    assert len(SPARSE_PATTERNS) == 11
    assert all(p.startswith("/*/") and p.endswith(".json") for p in SPARSE_PATTERNS)


def test_no_pattern_can_match_forbidden_content() -> None:
    for pattern in SPARSE_PATTERNS:
        for marker in FORBIDDEN_MARKERS:
            assert marker not in pattern
        assert not pattern.endswith("_tel.json")


def test_manifest_pins_each_season_to_a_sha() -> None:
    seasons = json.loads((ROOT / "data" / "manifest.json").read_text())["seasons"]
    assert sorted(seasons) == ["2022", "2023", "2024", "2025", "2026"]
    for season, entry in seasons.items():
        assert re.fullmatch(r"[0-9a-f]{40}", entry["sha"])
        assert entry["repo"] == f"https://github.com/TracingInsights/{season}"
