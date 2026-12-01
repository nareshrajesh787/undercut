"""Tyre rules are data with sources (SPEC §5.5)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

RULES = Path(__file__).resolve().parents[2] / "rules"
SEASONS = range(2022, 2027)


def load(season: int) -> list[dict]:
    doc = yaml.safe_load((RULES / f"{season}.yaml").read_text())
    assert doc["season"] == season
    return list(doc["rules"])


@pytest.mark.parametrize("season", SEASONS)
def test_every_season_has_a_rules_file_with_sources(season: int) -> None:
    rules = load(season)
    assert rules
    for rule in rules:
        assert rule["id"]
        assert re.match(r"^https?://\S+$", rule["source_url"])


@pytest.mark.parametrize("season", SEASONS)
def test_dry_race_needs_two_compounds(season: int) -> None:
    assert any(r.get("min_dry_compounds") == 2 for r in load(season))


def test_two_stop_rule_is_2025_monaco_only() -> None:
    for season in SEASONS:
        stops = [r for r in load(season) if "min_stops" in r]
        if season == 2025:
            assert [r["circuit"] for r in stops] == ["monaco"]
            assert stops[0]["min_stops"] == 2
        else:
            assert not stops


def test_every_manifest_season_has_a_rules_file() -> None:
    import json

    manifest = json.loads((RULES.parent / "data" / "manifest.json").read_text())
    for season in manifest["seasons"]:
        assert (RULES / f"{season}.yaml").is_file()
