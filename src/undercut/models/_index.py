"""Per-lake lookup tables and race ordering shared by the models (SPEC §6, §8.1).

Race order is ``(season, round)``: ``round`` is the rank of the race start time within the
season (docs/decisions.md), so "started before the target" is "smaller (season, round)".
Every model builds its training set through :func:`earlier_races`, which is the single place
the no-leakage rule (CLAUDE.md #2) is enforced for priors, hazards, pit loss and calibration.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import pandas as pd

from undercut.types import DRY_COMPOUNDS, Lake, RaceKey

RaceId = tuple[int, int]

LAP_COLUMNS = ("driver", "team", "lap", "lap_time_s", "compound", "tyre_age", "track_temp_c")


def as_int(x: Any) -> int:
    return int(x)


def race_id(key: RaceKey) -> RaceId:
    return (key.season, key.round)


def race_sessions(lake: Lake) -> pd.DataFrame:
    """Race sessions in start order."""
    s = lake["sessions"]
    return s[s["session_type"] == "Race"].sort_values(["season", "round"]).reset_index(drop=True)


def earlier_races(lake: Lake, target: RaceKey, *, dry_only: bool = True) -> pd.DataFrame:
    """Race sessions that started strictly before ``target`` (never the target itself)."""
    s = race_sessions(lake)
    before = (s["season"] < target.season) | (
        (s["season"] == target.season) & (s["round"] < target.round)
    )
    out = s[before]
    if dry_only:
        out = out[~out["is_wet"].astype(bool)]
    return out.reset_index(drop=True)


def total_laps_of(lake: Lake, target: RaceKey) -> int | None:
    """Scheduled laps of ``target``, or of its circuit's most recent earlier race."""
    s = race_sessions(lake)
    here = s[(s["season"] == target.season) & (s["round"] == target.round)]
    if len(here) and pd.notna(here["total_laps"].iloc[0]):
        return int(here["total_laps"].iloc[0])
    same = earlier_races(lake, target, dry_only=False)
    same = same[same["circuit_key"] == target.circuit_key]
    if len(same) and pd.notna(same["total_laps"].iloc[-1]):
        return int(same["total_laps"].iloc[-1])
    return None


class LakeIndex:
    """Race-level views of ``lake["laps"]``, built once per laps frame."""

    def __init__(self, lake: Lake) -> None:
        self.laps_ref = lake["laps"]
        self.sessions_ref = lake["sessions"]
        laps = self.laps_ref
        race = laps[laps["session_type"] == "Race"]
        self.full: dict[RaceId, pd.DataFrame] = {
            (as_int(s), as_int(r)): g.reset_index(drop=True)
            for (s, r), g in race.groupby(["season", "round"], sort=False)
        }
        self.dry_clean: dict[RaceId, pd.DataFrame] = {}
        self.estimates: dict[RaceId, object] = {}
        self.zscores: dict[tuple[RaceId, float], object] = {}

    def race_dry_clean(self, rid: RaceId) -> pd.DataFrame:
        got = self.dry_clean.get(rid)
        if got is None:
            full = self.full.get(rid)
            got = dry_clean(full) if full is not None else pd.DataFrame(columns=list(LAP_COLUMNS))
            self.dry_clean[rid] = got
        return got


def dry_clean(laps: pd.DataFrame) -> pd.DataFrame:
    """Rows usable to fit lap time: clean, dry compound, with a time and a tyre age."""
    keep = (
        laps["is_clean"].astype(bool)
        & laps["compound"].isin(DRY_COMPOUNDS)
        & laps["lap_time_s"].notna()
        & laps["tyre_age"].notna()
    )
    return laps.loc[keep].reset_index(drop=True)


_INDEXES: list[LakeIndex] = []
_MAX_INDEXES = 4


def lake_index(lake: Lake) -> LakeIndex:
    """Cached :class:`LakeIndex`, keyed on the identity of the laps and sessions frames."""
    for idx in _INDEXES:
        if idx.laps_ref is lake["laps"] and idx.sessions_ref is lake["sessions"]:
            return idx
    idx = LakeIndex(lake)
    _INDEXES.append(idx)
    del _INDEXES[:-_MAX_INDEXES]
    return idx


def as_ids(frame: pd.DataFrame) -> Iterable[RaceId]:
    return [(as_int(s), as_int(r)) for s, r in zip(frame["season"], frame["round"], strict=True)]
